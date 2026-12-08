# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import models


class ProductCategory(models.Model):
    _inherit = "product.category"

    def _l10n_ro_get_price_difference_account(self, warehouse=None):
        """348x of the warehouse, else of the category (the price difference
        account of the standard price), else 3482."""
        self.ensure_one()
        return (
            (warehouse and warehouse.l10n_ro_price_difference_account_id)
            or self.property_price_difference_account_id
            or self.env["account.chart.template"].ref(
                "pcg_3482", raise_if_not_found=False
            )
        )
