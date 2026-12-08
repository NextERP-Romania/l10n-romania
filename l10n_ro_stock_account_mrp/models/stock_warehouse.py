# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    l10n_ro_price_difference_account_id = fields.Many2one(
        "account.account",
        string="Price Difference Account (348)",
        check_company=True,
        help="348 of the products valued at standard price in this "
        "warehouse. Empty: the account of the product category, then 3482. "
        "The coefficient is computed per warehouse in any case.",
    )
