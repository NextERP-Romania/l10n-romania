# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class ProductCategory(models.Model):
    _inherit = "product.category"

    l10n_ro_overhead_percent = fields.Float(
        string="Production Overhead (%)",
        digits=(16, 2),
        help="Overhead added to the cost of the products of this category "
        "made on a manufacturing order: this percentage of the components "
        "consumed plus the work center cost. It is also added by "
        '"Compute Price from BoM". Leave the overhead rate of the work '
        "centers at 0 when you use it, or the overhead is counted twice.",
    )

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
