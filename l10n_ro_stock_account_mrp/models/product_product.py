# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from collections import defaultdict

from odoo import fields, models


class ProductProduct(models.Model):
    _inherit = "product.product"

    def _l10n_ro_is_standard_real_time(self):
        self.ensure_one()
        return (
            self.env.company.l10n_ro_accounting
            and self.is_storable
            and self.cost_method == "standard"
            and self.valuation == "real_time"
        )

    def _compute_bom_price(self, bom, boms_to_recompute=False, byproduct_bom=False):
        """Add the production overhead of the category of the product the
        BoM makes, as on the manufacturing order: a semi-finished product
        brings its own."""
        price = super()._compute_bom_price(
            bom, boms_to_recompute=boms_to_recompute, byproduct_bom=byproduct_bom
        )
        percent = bom and bom.product_tmpl_id.categ_id.l10n_ro_overhead_percent
        if price and percent and self.env.company.l10n_ro_accounting:
            price *= 1 + percent / 100
        return price

    def _l10n_ro_stock_journal(self):
        self.ensure_one()
        return (
            self.product_tmpl_id.get_product_accounts()["stock_journal"]
            or self.env.company.account_stock_journal_id
        )

    def _l10n_ro_stock_by_warehouse(self):
        """Quantity on hand per (warehouse, stock account)."""
        self.ensure_one()
        quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.id),
                ("company_id", "=", self.env.company.id),
                ("location_id.usage", "=", "internal"),
            ]
        )
        default = self.product_tmpl_id.get_product_accounts()["stock_valuation"]
        by_location = self.categ_id.l10n_ro_stock_account_change
        qty = defaultdict(float)
        for quant in quants:
            location = quant.location_id
            account = (
                by_location and location.l10n_ro_property_stock_valuation_account_id
            ) or default
            qty[(location.warehouse_id, account)] += quant.quantity
        return qty

    def _change_standard_price(self, old_price):
        # The stock keeps its actual cost when the standard price changes:
        # the revaluation moves the difference between 345 and the 348 of
        # each warehouse.
        to_post = []
        for product in self:
            if product not in old_price or not product._l10n_ro_is_standard_real_time():
                continue
            delta = product.standard_price - old_price[product]
            if delta:
                to_post.append(
                    (product, old_price[product], product._l10n_ro_stock_by_warehouse())
                )
        res = super()._change_standard_price(old_price)
        for product, old, stock in to_post:
            product._l10n_ro_post_standard_revaluation(old, stock)
        return res

    def _l10n_ro_post_standard_revaluation(self, old_price, stock):
        self.ensure_one()
        currency = self.env.company.currency_id
        delta = self.standard_price - old_price
        lines = []
        for (warehouse, account), qty in stock.items():
            diff = currency.round(delta * qty)
            diff_account = self.categ_id._l10n_ro_get_price_difference_account(
                warehouse
            )
            if currency.is_zero(diff) or not diff_account:
                continue
            lines += [
                (account, diff, self, warehouse),
                (diff_account, -diff, self, warehouse),
            ]
        if not lines:
            return
        ref = self.env._(
            "%(product)s - standard price %(old)s -> %(new)s",
            product=self.display_name,
            old=old_price,
            new=self.standard_price,
        )
        return self.env.company._l10n_ro_post_entry(
            self._l10n_ro_stock_journal(),
            fields.Date.context_today(self),
            ref,
            "revaluation",
            lines,
        )
