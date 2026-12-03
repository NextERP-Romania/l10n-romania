# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    l10n_ro_retail_zone_id = fields.Many2one(
        "l10n.ro.retail.zone",
        string="Retail Zone",
        index="btree_not_null",
        help="Zone of the shop: its manager approves the shelf price "
        "proposals raised on receipts, and its minimum markup rules apply.",
    )
