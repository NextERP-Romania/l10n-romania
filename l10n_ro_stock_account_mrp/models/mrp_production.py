# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from collections import defaultdict

from odoo import fields, models
from odoo.tools import float_round


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    l10n_ro_wip_active = fields.Boolean(
        string="Work in Progress Booked",
        copy=False,
        readonly=True,
        help="The consumptions and times of this order are booked 331 = 711 "
        "as they are recorded.",
    )
    l10n_ro_wip_move_ids = fields.One2many(
        "account.move", "l10n_ro_wip_production_id", string="Work in Progress"
    )
    l10n_ro_overhead_cost = fields.Monetary(
        string="Production Overhead",
        currency_field="company_currency_id",
        copy=False,
        readonly=True,
        help="Overhead added to the cost of the finished product: the "
        "overhead percentage of its category applied to the components "
        "consumed plus the work center cost.",
    )
    company_currency_id = fields.Many2one(related="company_id.currency_id")

    # ------------------------------------------------------------------
    # 348 - actual cost against standard price
    # ------------------------------------------------------------------

    def _l10n_ro_warehouse(self):
        self.ensure_one()
        return self.location_dest_id.warehouse_id or self.picking_type_id.warehouse_id

    def _l10n_ro_overhead_percent(self):
        self.ensure_one()
        return self.product_id.categ_id.l10n_ro_overhead_percent

    def _cal_price(self, consumed_moves):
        """Add the production overhead of the category to the finished
        product, and keep the actual cost of a finished product valued at
        standard price; mrp_account computes it only for FIFO and average."""
        work_center_cost = sum(wo._cal_cost() for wo in self.workorder_ids)
        res = super()._cal_price(consumed_moves)
        if not self.company_id.l10n_ro_accounting:
            return res
        finished_moves = self.move_finished_ids.filtered(
            lambda m: (
                m.product_id == self.product_id
                and m.state not in ("done", "cancel")
                and m.product_uom.compare(m.quantity, 0) > 0
            )
        )
        if not finished_moves:
            return res
        quantity = sum(
            move.product_uom._compute_quantity(move.quantity, move.product_id.uom_id)
            for move in finished_moves
        )
        byproduct_moves = self.move_byproduct_ids.filtered(
            lambda m: (
                m.state not in ("done", "cancel")
                and m.product_uom.compare(m.quantity, 0) > 0
            )
        )
        byproduct_share = sum(byproduct_moves.mapped("cost_share"))
        percent = self._l10n_ro_overhead_percent()
        if finished_moves.product_id.cost_method != "standard":
            if percent and quantity:
                overhead = (
                    (sum(consumed_moves.mapped("value")) + work_center_cost)
                    * percent
                    / 100
                )
                self._l10n_ro_add_overhead(
                    overhead, finished_moves, quantity, byproduct_moves
                )
            return res
        # Components taken out before the close (early consumption) belong to
        # the cost as well, once: a backorder must not charge them again.
        charged = (
            consumed_moves | self.move_raw_ids.filtered(lambda m: m.state == "done")
        ).filtered(lambda m: not m.l10n_ro_cost_charged)
        charged.l10n_ro_cost_charged = True
        base_cost = sum(charged.mapped("value")) + work_center_cost
        overhead = base_cost * percent / 100
        self.l10n_ro_overhead_cost += overhead
        total_cost = base_cost + overhead + self.extra_cost * quantity
        total_cost *= float_round(1 - byproduct_share / 100, precision_rounding=0.0001)
        for move in finished_moves:
            qty = move.product_uom._compute_quantity(
                move.quantity, move.product_id.uom_id
            )
            move.l10n_ro_production_cost = total_cost * qty / quantity
        return res

    def _l10n_ro_add_overhead(self, overhead, finished_moves, quantity, byproducts):
        """Spread the overhead over the unit prices mrp_account has set, in
        the same shares as the rest of the cost."""
        self.ensure_one()
        self.l10n_ro_overhead_cost += overhead
        byproduct_share = 0
        for byproduct in byproducts:
            byproduct_share += byproduct.cost_share
            if byproduct.product_id.cost_method not in ("fifo", "average"):
                continue
            qty = byproduct.product_uom._compute_quantity(
                byproduct.quantity, byproduct.product_id.uom_id
            )
            if qty:
                byproduct.price_unit += overhead * byproduct.cost_share / 100 / qty
        share = float_round(1 - byproduct_share / 100, precision_rounding=0.0001)
        finished_moves.price_unit += overhead * share / quantity

    def _post_inventory(self, cancel_backorder=False):
        todo = self.move_finished_ids.filtered(lambda m: m.state != "done")
        for production in self.filtered(lambda p: p.company_id.l10n_ro_accounting):
            # what belongs to the past months, before it is reversed
            production._l10n_ro_wip_update()
        res = super(
            MrpProduction, self.with_context(l10n_ro_wip_skip=True)
        )._post_inventory(cancel_backorder=cancel_backorder)
        done = todo.filtered(lambda m: m.state == "done")
        for move in done.filtered("l10n_ro_production_cost"):
            move.production_id._l10n_ro_post_price_difference(move)
        for production in done.production_id:
            production._l10n_ro_wip_reverse()
        return res

    def button_mark_done(self):
        # the timers closed by the close are part of the finished product
        return super(
            MrpProduction, self.with_context(l10n_ro_wip_skip=True)
        ).button_mark_done()

    def _l10n_ro_post_price_difference(self, move):
        """348 = 711 for the actual cost above the standard value of the
        finished product (in red when below)."""
        self.ensure_one()
        currency = self.company_id.currency_id
        diff = currency.round(move.l10n_ro_production_cost - move.value)
        product = move.product_id
        warehouse = move.location_dest_id.warehouse_id or self._l10n_ro_warehouse()
        diff_account = product.categ_id._l10n_ro_get_price_difference_account(warehouse)
        if currency.is_zero(diff) or not diff_account:
            return
        accounts = product.product_tmpl_id.with_context(
            l10n_ro_stock_move=move
        ).get_product_accounts()
        ref = self.env._(
            "%(mo)s - price difference %(product)s",
            mo=self.name,
            product=product.display_name,
        )
        return self.company_id._l10n_ro_post_entry(
            product._l10n_ro_stock_journal(),
            move.date.date(),
            ref,
            "production",
            [
                (diff_account, diff, product, warehouse),
                (accounts["expense"], -diff, product, warehouse),
            ],
        )

    # ------------------------------------------------------------------
    # 331 - work in progress
    # ------------------------------------------------------------------

    def _l10n_ro_wip_sources(self):
        """Components taken out and times recorded while the order is open,
        each with its date and value."""
        self.ensure_one()
        sources = []
        for move in self.move_raw_ids.filtered(lambda m: m.state == "done"):
            sources.append((move, move.date.date(), abs(move.value)))
        times = self.workorder_ids.time_ids.filtered("date_end")
        for time in times:
            sources.append((time, time.date_end.date(), time._l10n_ro_wip_value()))
        return sources

    def _l10n_ro_wip_update(self, today=None):
        """Book what is due in work in progress, according to the mode of
        the company."""
        self.ensure_one()
        company = self.company_id
        if not company.l10n_ro_accounting or company.l10n_ro_wip_mode == "wizard":
            return
        sources = self._l10n_ro_wip_sources()
        if not sources:
            return
        if company.l10n_ro_wip_mode == "cross_month" and not self.l10n_ro_wip_active:
            months = {(date.year, date.month) for _src, date, _val in sources}
            if today:
                months.add((today.year, today.month))
            if len(months) < 2:
                return
        self.l10n_ro_wip_active = True
        pending = [s for s in sources if not s[0].l10n_ro_wip_move_id]
        self._l10n_ro_wip_post(pending)

    def _l10n_ro_wip_post(self, sources):
        """331 = 711, one entry per day."""
        self.ensure_one()
        currency = self.company_id.currency_id
        by_date = defaultdict(list)
        for source, date, value in sources:
            by_date[date].append((source, value))
        wip_account, production_account = self.company_id._l10n_ro_wip_accounts()
        product = self.product_id
        warehouse = self._l10n_ro_warehouse()
        for date, items in sorted(by_date.items()):
            amount = currency.round(sum(value for _source, value in items))
            records = [source for source, _value in items]
            if currency.is_zero(amount):
                move = self.env["account.move"]
            else:
                ref = self.env._("%(mo)s - work in progress", mo=self.name)
                move = self.company_id._l10n_ro_post_entry(
                    product._l10n_ro_stock_journal(),
                    date,
                    ref,
                    "wip",
                    [
                        (wip_account, amount, product, warehouse),
                        (production_account, -amount, product, warehouse),
                    ],
                    l10n_ro_wip_production_id=self.id,
                )
            for record in records:
                record.sudo().l10n_ro_wip_move_id = move or False

    def _l10n_ro_wip_reverse(self):
        """The finished product takes the work in progress over: 711 = 331
        for everything booked on the order."""
        self.ensure_one()
        to_reverse = self.l10n_ro_wip_move_ids.filtered(
            lambda m: (
                m.l10n_ro_price_difference_type == "wip"
                and m.state == "posted"
                and not m.l10n_ro_wip_reversed
            )
        )
        if not to_reverse:
            return
        wip_account, production_account = self.company_id._l10n_ro_wip_accounts()
        wip_lines = to_reverse.line_ids.filtered(
            lambda line: line.account_id == wip_account
        )
        amount = sum(wip_lines.mapped("balance"))
        product = self.product_id
        warehouse = self._l10n_ro_warehouse()
        ref = self.env._("%(mo)s - work in progress reversal", mo=self.name)
        self.company_id._l10n_ro_post_entry(
            product._l10n_ro_stock_journal(),
            fields.Date.context_today(self),
            ref,
            "wip_reversal",
            [
                (production_account, amount, product, warehouse),
                (wip_account, -amount, product, warehouse),
            ],
            l10n_ro_wip_production_id=self.id,
        )
        to_reverse.sudo().l10n_ro_wip_reversed = True
