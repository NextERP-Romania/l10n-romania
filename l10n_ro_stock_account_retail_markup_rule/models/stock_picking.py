# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from collections import defaultdict

from odoo import models
from odoo.tools import float_compare, float_is_zero


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _l10n_ro_markup_moves(self):
        """Moves received from a supplier into a shop that belongs to a zone."""
        return self.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
            and m.location_id.usage == "supplier"
            and m.location_dest_id.l10n_ro_retail
            and m.location_dest_id.warehouse_id.l10n_ro_retail_zone_id
            and m.product_id.is_storable
        )

    def _action_done(self):
        moves = self._l10n_ro_markup_moves()
        # What the goods already in the zone cost has to be read before the
        # receipt: an average cost absorbs the new purchase once it is done.
        held = moves._l10n_ro_zone_held_costs() if moves else {}
        res = super()._action_done()
        if moves:
            moves.filtered(lambda m: m.state == "done")._l10n_ro_propose_prices(held)
        return res


class StockMove(models.Model):
    _inherit = "stock.move"

    def _l10n_ro_zone_held_costs(self):
        """``{(zone_id, product_id): highest unit cost}`` of the goods still
        in stock in the shops of each zone.

        Two readings are combined, and the highest wins. The markup ledger of
        each shop gives the unit cost its stock is carried at, whatever the
        costing method. For FIFO products, the receipts still on the stack
        that landed in a shop of the zone give the cost of each layer, so an
        older, dearer layer is not averaged away by a cheaper one.
        """
        result = defaultdict(float)
        Ledger = self.env["l10n.ro.retail.markup.line"].sudo()
        by_zone = defaultdict(lambda: self.env["product.product"])
        for move in self:
            zone = move.location_dest_id.warehouse_id.l10n_ro_retail_zone_id
            by_zone[zone] |= move.product_id
        for zone, products in by_zone.items():
            warehouses = zone.warehouse_ids
            for _warehouse, product, qty, cost in Ledger._read_group(
                [
                    ("warehouse_id", "in", warehouses.ids),
                    ("product_id", "in", products.ids),
                ],
                groupby=["warehouse_id", "product_id"],
                aggregates=["quantity:sum", "cost:sum"],
            ):
                if (
                    float_compare(
                        qty or 0.0, 0.0, precision_rounding=product.uom_id.rounding
                    )
                    > 0
                ):
                    key = (zone.id, product.id)
                    result[key] = max(result[key], cost / qty)
            fifo = products.filtered(lambda p: p.cost_method == "fifo")
            for product, qty_by_move in (
                fifo.sudo().with_company(zone.company_id)._get_remaining_moves().items()
            ):
                for layer, qty in qty_by_move.items():
                    if (
                        float_is_zero(qty, precision_rounding=product.uom_id.rounding)
                        or not layer.quantity
                        or layer.location_dest_id.warehouse_id not in warehouses
                    ):
                        continue
                    key = (zone.id, product.id)
                    result[key] = max(result[key], layer.value / layer.quantity)
        return dict(result)

    def _l10n_ro_unit_cost(self):
        self.ensure_one()
        if self.quantity and self.value:
            return self.value / self.quantity
        return self.price_unit or self.product_id.standard_price

    def _l10n_ro_propose_prices(self, held):
        """Open a proposal per receipt and zone where the shelf price of the
        zone no longer keeps the minimum markup."""
        Rule = self.env["l10n.ro.retail.markup.rule"]
        lines_by_key = defaultdict(dict)
        for move in self:
            picking = move.picking_id
            warehouse = move.location_dest_id.warehouse_id
            zone = warehouse.l10n_ro_retail_zone_id
            product = move.product_id
            rule = Rule._l10n_ro_find(
                product,
                partner=picking.partner_id,
                zone=zone,
                company=move.company_id,
            )
            if not rule:
                continue
            factor = 1.0 + rule.min_markup / 100.0
            new_cost = move._l10n_ro_unit_cost()
            max_cost = max(new_cost, held.get((zone.id, product.id), 0.0))
            proposed = product._l10n_ro_minimum_retail_price(
                max_cost * factor, company=move.company_id, warehouse=warehouse
            )
            proposed = move.company_id.currency_id.round(proposed)
            current = move._l10n_ro_zone_shelf_price(zone, warehouse)
            rounding = move.company_id.currency_id.rounding
            if float_compare(proposed, current, precision_rounding=rounding) <= 0:
                continue
            key = (picking, zone)
            line = lines_by_key[key].get(product.id)
            if line and line["proposed_price"] >= proposed:
                continue
            lines_by_key[key][product.id] = {
                "product_id": product.id,
                "current_price": current,
                "new_cost": new_cost,
                "max_cost": max_cost,
                "min_markup": rule.min_markup,
                "proposed_price": proposed,
                "approved_price": proposed,
            }
        Proposal = self.env["l10n.ro.retail.markup.proposal"].sudo()
        for (picking, zone), lines in lines_by_key.items():
            Proposal.create(
                {
                    "zone_id": zone.id,
                    "company_id": zone.company_id.id,
                    "picking_id": picking.id,
                    "partner_id": picking.partner_id.id,
                    "line_ids": [(0, 0, vals) for vals in lines.values()],
                }
            )

    def _l10n_ro_zone_shelf_price(self, zone, warehouse):
        """Current shelf price of the zone, VAT included: the zone pricelist,
        or the shop's own one when the zone has none."""
        self.ensure_one()
        product = self.product_id
        if zone.pricelist_id:
            price = zone.pricelist_id._get_product_price(product, 1.0)
            company = self.company_id
            if zone.pricelist_id.currency_id != company.currency_id:
                price = zone.pricelist_id.currency_id._convert(
                    price, company.currency_id, company, self.date
                )
            return price
        prices = product._l10n_ro_get_retail_prices_batch(warehouse=warehouse)
        return prices.get(product.id, {}).get("price_with_vat", 0.0)
