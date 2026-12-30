# Copyright (C) 2025 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import logging
from collections import defaultdict

from odoo import fields, models
from odoo.fields import Domain
from odoo.tools import SQL

_logger = logging.getLogger(__name__)


class ProductProduct(models.Model):
    _name = "product.product"
    _inherit = ["product.product", "l10n.ro.mixin"]

    # Incoming moves read per (product, location) by the batch stack walk;
    # a deeper stack is left to the one-pair walk of _run_fifo_get_stack.
    _l10n_ro_fifo_prime_depth = 100

    def _compute_value(self):
        """Compute totals of multiple svl related values"""
        company_id = self.env.company
        self.company_currency_id = company_id.currency_id
        ro_fifo_products = self.filtered(
            lambda p: company_id.fifo_per_location
            and p.cost_method == "fifo"
            and not p.lot_valuated
        )
        res = super(ProductProduct, self - ro_fifo_products)._compute_value()
        # Share a request-scoped cache across all FIFO stack lookups in this
        # batch — reduces N SQL queries to 1 per (product, location).
        cache = self.env.context.get("fifo_stack_cache")
        if cache is None:
            cache = {}
            ro_fifo_products = ro_fifo_products.with_context(fifo_stack_cache=cache)
        for product in ro_fifo_products:
            at_date = fields.Datetime.to_datetime(product.env.context.get("to_date"))
            if at_date:
                product = product.with_context(at_date=at_date)
            qty_available = product.sudo(False)._with_valuation_context().qty_available
            # The stack is per location, so the product's value is the sum of
            # the per-location values (what the quants show). One FIFO run on
            # the whole company would pick its own layers.
            product.total_value = product._l10n_ro_fifo_value_by_location(
                at_date=at_date
            )
            product.avg_cost = (
                product.total_value / qty_available if qty_available else 0
            )
        return res

    def _l10n_ro_fifo_value_by_location(self, at_date=None):
        """FIFO value of the product in every valued internal location,
        summed. The locations are the ones a done move brought it to."""
        self.ensure_one()
        valued = self._with_valuation_context()
        domain = [
            ("product_id", "=", self.id),
            ("state", "=", "done"),
            ("company_id", "=", self.env.company.id),
        ]
        if at_date:
            domain.append(("date", "<=", at_date))
        locations = (
            self.env["stock.move"]
            .sudo()
            .search(domain)
            .location_dest_id.filtered(
                lambda loc: loc.id in valued.env.context["location"]
            )
        )
        total = 0.0
        for location in locations:
            qty = (
                self.sudo(False)
                .with_context(
                    location=location.id,
                    strict=True,
                    owners=valued.env.context.get("owners"),
                )
                .qty_available
            )
            if self.uom_id.compare(qty, 0) <= 0:
                continue
            total += self._run_fifo_value(qty, at_date=at_date, location=location)
        return total

    def _get_remaining_moves_ro(self, lot=None, at_date=None, location=None):
        """Returns a dictionary of stock moves and their remaining quantities
        for each product in self."""
        moves_qty_by_product = {}
        for product in self:
            if location:
                product = product.with_context(location=location.ids)
            moves, remaining_qty = product._run_fifo_get_stack(
                lot=lot, at_date=at_date, location=location
            )
            moves = self.env["stock.move"].concat(*moves)
            if not moves:
                continue
            # ``_get_valued_qty`` returns the quantity in the product's
            # reference UoM (like core's ``_get_remaining_moves`` does), while
            # ``move.quantity`` is expressed in the move's own UoM. Using the
            # latter mixes units in the stack as soon as an incoming move was
            # encoded in a secondary UoM (product in m, reception in mm).
            qty_by_move = {m: m._get_valued_qty() for m in moves[1:]}
            qty_by_move[moves[0]] = remaining_qty
            moves_qty_by_product[product] = qty_by_move
        return moves_qty_by_product

    def _get_cogs_value(self, quantity):
        ro_fifo_products = self.filtered(
            lambda p: self.env.company.fifo_per_location
            and p.cost_method == "fifo"
            and not p.lot_valuated
        )
        res = super(ProductProduct, self - ro_fifo_products)._get_cogs_value(quantity)
        ro_fifo_products._run_fifo_value(quantity)
        return res

    def _run_fifo_value(self, quantity, lot=None, at_date=None, location=None):
        """Returns the total value for the next outgoing product base on the
        qty give as argument."""
        fifo_list = self._run_fifo_layers(
            quantity, lot=lot, at_date=at_date, location=location, describe=False
        )
        total_value = sum(item["value"] for item in fifo_list)
        return total_value

    def _run_fifo(self, quantity, lot=None, at_date=None, location=None):
        """Returns the total *value* (float) for the next outgoing product
        based on the qty given as argument.

        This keeps the core ``_run_fifo`` contract: core callers
        (``_run_fifo_batch``, ``account.move.line``, ``stock.move``,
        ``stock.lot``) divide or assign the result as a float. The RO
        ``fifo_per_location`` flow derives that value from the per-location
        FIFO layers (see ``_run_fifo_layers``); every other case falls back
        to core. This must not return a list, otherwise a RO product reaching
        a core caller (e.g. in a multi-company read where the active company
        has ``fifo_per_location`` set) crashes with ``list / float``.
        """
        self.ensure_one()
        is_ro_fifo = (
            self.env.company.fifo_per_location
            and self.cost_method == "fifo"
            and not self.lot_valuated
        )
        if not is_ro_fifo:
            return super()._run_fifo(
                quantity, lot=lot, at_date=at_date, location=location
            )
        return self._run_fifo_value(
            quantity, lot=lot, at_date=at_date, location=location
        )

    def _run_fifo_layers(
        self, quantity, lot=None, at_date=None, location=None, describe=True
    ):
        """Returns the list of quantity/value slices (dicts with ``move_id``,
        ``quantity``, ``value`` and ``description``) consumed to satisfy the
        given outgoing ``quantity``. Used by ``_run_fifo_value`` and by the
        outgoing move split (RO ``fifo_per_location`` flow).

        ``describe=False`` leaves the move slices without a description: the
        name of every move in the stack costs more than the walk itself when
        only the value is wanted (a stock list valuing thousands of quants).

        Despite the ``layers`` in the name, these are slices of the incoming
        ``stock.move`` records making up the location stack: 19.0 values the
        moves themselves (``stock.move.value``), there is no
        ``stock.valuation.layer`` any more."""
        self.ensure_one()
        ro_fifo_products = self.filtered(
            lambda p: self.env.company.fifo_per_location
            and p.cost_method == "fifo"
            and not p.lot_valuated
        )
        if not ro_fifo_products:
            return [
                {
                    "move_id": False,
                    "quantity": quantity,
                    "value": super()._run_fifo(
                        quantity, lot=lot, at_date=at_date, location=location
                    ),
                    "description": self.display_name,
                }
            ]
        if self.uom_id.compare(quantity, 0) <= 0:
            return [
                {
                    "move_id": False,
                    "quantity": quantity,
                    "value": quantity * self.standard_price,
                    "description": self.env._(
                        "Forced value for %(qty)s units", qty=quantity
                    ),
                }
            ]

        fifo_list = []
        remaining_moves = self._get_remaining_moves_ro(
            lot=lot, at_date=at_date, location=location
        ).get(self, {})
        fifo_stack = sorted(remaining_moves.keys(), key=lambda sm: (sm.date, sm.id))
        # Going up to get the quantity in the argument
        while quantity > 0 and fifo_stack:
            move = fifo_stack.pop(0)
            move_values = {
                "move_id": move.id,
                "quantity": move.remaining_qty,
                "value": move.remaining_value,
                "description": move.display_name if describe else False,
            }
            if at_date:
                move_values = move._get_value_data(at_date=at_date)
                move_values["move_id"] = move.id
            rem_qty = move_values["quantity"]
            move_value = move_values["value"]
            # A move in the stack can have nothing left to consume: an incoming
            # move whose valued quantity is zero (all its lines excluded from
            # valuation, or a quantity corrected to 0 after validation), or a
            # quantity that rounds to zero in the product UoM. Skip it so the
            # returned list stays free of zero-quantity entries - the outgoing
            # move split cannot turn those into stock moves.
            if self.uom_id.compare(rem_qty, 0) <= 0:
                continue
            if rem_qty >= quantity:
                reserved_qty = min(quantity, rem_qty)
                fifo_list.append(
                    {
                        "move_id": move.id,
                        "quantity": reserved_qty,
                        "value": move_value * reserved_qty / rem_qty,
                        "description": move.display_name if describe else False,
                    }
                )
                quantity -= reserved_qty
            else:
                fifo_list.append(move_values)
                quantity -= move_values["quantity"]
        # When we required more quantity than available we extrapolate
        # with the last known price
        if quantity > 0:
            fifo_list.append(
                {
                    "move_id": False,
                    "quantity": quantity,
                    "value": quantity * self.standard_price,
                    "description": self.env._(
                        "Forced value for %(qty)s units", qty=quantity
                    ),
                }
            )
        return fifo_list

    def _run_fifo_get_stack(self, lot=None, at_date=None, location=None):
        ro_fifo_products = self.filtered(
            lambda p: self.env.company.fifo_per_location
            and p.cost_method == "fifo"
            and not p.lot_valuated
        )
        if not ro_fifo_products:
            return super()._run_fifo_get_stack(
                lot=lot, at_date=at_date, location=location
            )

        # Request-scoped cache. Callers (reports, batched _compute_value)
        # can pre-populate ``fifo_stack_cache={}`` in context to share
        # results across many (product, location) lookups.
        cache = self.env.context.get("fifo_stack_cache")
        cache_key = None
        if cache is not None:
            cache_key = (
                self.id,
                location.id if location else None,
                lot.id if lot else None,
                at_date,
            )
            if cache_key in cache:
                return cache[cache_key]

        external_location = location and location.is_valued_external
        fifo_stack = []
        fifo_stack_size = 0
        if location:
            # ``strict=True`` keeps qty_available counted at this exact
            # location only (not its descendants). Without it, a parent
            # location like WH1/Stock would see its sublocations' quantities
            # and over-state the FIFO stack — and a transfer Stock→Sub-A
            # would consume from the parent's stack twice (once for the
            # transfer itself, then again when subsequent operations re-walk
            # the parent's inflated stack).
            self = self.with_context(  # noqa: PLW0642
                location=location.ids, strict=True
            )
            fifo_stack_size = self.with_context(to_date=at_date).qty_available
        elif lot:
            fifo_stack_size = lot.product_qty
        else:
            fifo_stack_size = (
                self._with_valuation_context()
                .with_context(to_date=at_date)
                .qty_available
            )
        # Use UoM rounding for the comparison so fractional quantities
        # (kg, m, etc.) are handled correctly.
        if self.uom_id.compare(fifo_stack_size, 0) <= 0:
            return fifo_stack, 0

        moves_domain = Domain(
            [
                ("product_id", "=", self.id),
                ("company_id", "=", self.env.company.id),
                ("state", "=", "done"),
            ]
        )
        if lot:
            moves_domain &= Domain([("move_line_ids.lot_id", "in", lot.id)])
        if at_date:
            moves_domain &= Domain([("date", "<=", at_date)])
        if location:
            moves_domain &= Domain([("location_dest_id", "=", location.id)])
        if external_location:
            moves_domain &= Domain([("is_out", "=", True)])
        else:
            moves_domain &= Domain([("is_in", "=", True)])
        # Base limit to 100 to avoid issue with other UoM than Unit
        initial_limit = max(int(fifo_stack_size) * 10, 100)
        moves_in = self.env["stock.move"].search(
            moves_domain, order="date desc, id desc", limit=initial_limit
        )
        # Prefetch move_line_ids + the fields used by _get_valued_qty so we
        # don't hit the DB once per move in the walk below. Eliminates N
        # round-trips on stacks with many incoming moves (~95% speedup on
        # cold caches with 500+ moves).
        if moves_in:
            moves_in.move_line_ids.fetch(
                [
                    "quantity_product_uom",
                    "picked",
                    "owner_id",
                    "location_id",
                    "location_dest_id",
                    "lot_id",
                ]
            )
        remaining_qty_on_first_stack_move = 0
        current_offset = 0
        idx = 0
        # Go to the bottom of the stack. Iterate by index instead of slicing
        # the recordset (recordset slicing creates a new recordset each step,
        # so the legacy approach was O(N^2) over the stack walk).
        while self.uom_id.compare(fifo_stack_size, 0) > 0 and idx < len(moves_in):
            move = moves_in[idx]
            idx += 1
            in_qty = move._get_valued_qty()
            # Moves that value nothing (all lines excluded from valuation,
            # quantity corrected to 0 after validation) must not enter the
            # stack: they would be reported with a remaining quantity of zero.
            if self.uom_id.compare(in_qty, 0) > 0:
                fifo_stack.append(move)
                remaining_qty_on_first_stack_move = min(in_qty, fifo_stack_size)
                fifo_stack_size -= in_qty
            if self.uom_id.compare(fifo_stack_size, 0) > 0 and idx >= len(moves_in):
                # We need to fetch more moves
                current_offset += 1
                moves_in = self.env["stock.move"].search(
                    moves_domain,
                    order="date desc, id desc",
                    offset=current_offset * initial_limit,
                    limit=initial_limit,
                )
                if moves_in:
                    moves_in.move_line_ids.fetch(
                        [
                            "quantity_product_uom",
                            "picked",
                            "owner_id",
                            "location_id",
                            "location_dest_id",
                            "lot_id",
                        ]
                    )
                idx = 0
        fifo_stack.reverse()
        result = (fifo_stack, remaining_qty_on_first_stack_move)
        if cache is not None and cache_key is not None:
            cache[cache_key] = result
        return result

    def _l10n_ro_prime_fifo_stacks(self, pairs):
        """Put in the ``fifo_stack_cache`` of the context the location stacks
        of many ``(product_id, location_id)`` pairs, without lot or date: the
        stacks ``_run_fifo_get_stack`` builds one pair at a time, three
        queries per pair, read here once for all the pairs.

        A pair whose stack goes deeper than the moves read here stays out of
        the cache, and ``_run_fifo_get_stack`` walks it as before."""
        cache = self.env.context.get("fifo_stack_cache")
        company = self.env.company
        if cache is None or not company.fifo_per_location:
            return
        products = self.browse(list({product_id for product_id, __ in pairs}))
        products = products.filtered(
            lambda p: p.cost_method == "fifo" and not p.lot_valuated
        )
        pairs = {
            pair
            for pair in pairs
            if pair[0] in products.ids and (*pair, None, None) not in cache
        }
        if not pairs:
            return
        product_ids_by_location_id = defaultdict(list)
        for product_id, location_id in pairs:
            product_ids_by_location_id[location_id].append(product_id)
        locations = self.env["stock.location"].browse(list(product_ids_by_location_id))

        # Stack size: the quantity at the location itself, like the one-pair
        # walk reads it (strict, so not counting the sublocations).
        qty_by_pair = {}
        for location in locations:
            location_products = self.browse(
                product_ids_by_location_id[location.id]
            ).with_context(location=location.ids, strict=True, to_date=None)
            for product in location_products:
                qty_by_pair[(product.id, location.id)] = product.qty_available

        # The last incoming moves of every pair, newest first. The moves are
        # searched through the ORM so the record rules apply as in the
        # one-pair walk; only the cut at the depth is plain SQL.
        Move = self.env["stock.move"]
        Move.flush_model()
        depth = self._l10n_ro_fifo_prime_depth
        move_ids = []
        for external, group_locations in locations.grouped(
            lambda loc: bool(loc.is_valued_external)
        ).items():
            query = Move._search(
                [
                    ("product_id", "in", products.ids),
                    ("company_id", "=", company.id),
                    ("state", "=", "done"),
                    ("location_dest_id", "in", group_locations.ids),
                    ("is_out" if external else "is_in", "=", True),
                ]
            )
            self.env.cr.execute(
                SQL(
                    """
                    SELECT id FROM (
                        SELECT id, product_id, location_dest_id,
                               row_number() OVER (
                                   PARTITION BY product_id, location_dest_id
                                   ORDER BY date DESC, id DESC
                               ) AS depth
                          FROM stock_move
                         WHERE id IN %(move_ids)s
                    ) moves
                    WHERE depth <= %(depth)s
                    ORDER BY product_id, location_dest_id, depth
                    """,
                    move_ids=query.subselect(),
                    depth=depth,
                )
            )
            move_ids += [row[0] for row in self.env.cr.fetchall()]
        moves = Move.browse(move_ids)
        # what _get_valued_qty reads, for all the moves at once
        moves.fetch(["product_id", "location_dest_id", "state", "is_in", "is_out"])
        moves.move_line_ids.fetch(
            [
                "quantity_product_uom",
                "picked",
                "owner_id",
                "location_id",
                "location_dest_id",
                "lot_id",
            ]
        )
        moves_by_pair = defaultdict(list)
        for move in moves:
            moves_by_pair[(move.product_id.id, move.location_dest_id.id)].append(move)

        # Go down each stack like _run_fifo_get_stack does.
        for pair in pairs:
            product = self.browse(pair[0])
            stack_size = qty_by_pair.get(pair, 0)
            fifo_stack = []
            remaining_qty_on_first_stack_move = 0
            pair_moves = moves_by_pair.get(pair, [])
            if product.uom_id.compare(stack_size, 0) > 0:
                for move in pair_moves:
                    in_qty = move._get_valued_qty()
                    if product.uom_id.compare(in_qty, 0) > 0:
                        fifo_stack.append(move)
                        remaining_qty_on_first_stack_move = min(in_qty, stack_size)
                        stack_size -= in_qty
                    if product.uom_id.compare(stack_size, 0) <= 0:
                        break
                if (
                    product.uom_id.compare(stack_size, 0) > 0
                    and len(pair_moves) >= depth
                ):
                    # deeper than the moves read: leave it to the one-pair walk
                    continue
            fifo_stack.reverse()
            cache[(*pair, None, None)] = (
                fifo_stack,
                remaining_qty_on_first_stack_move,
            )
