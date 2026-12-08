# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    l10n_ro_price_difference_type = fields.Selection(
        [
            ("production", "Production Difference (348)"),
            ("revaluation", "Standard Price Revaluation (348)"),
            ("allocation", "Monthly Allocation (348)"),
            ("wip", "Work in Progress (331)"),
            ("wip_reversal", "Work in Progress Reversal (331)"),
        ],
        string="Production Entry",
        readonly=True,
        copy=False,
        index="btree_not_null",
    )
    l10n_ro_wip_production_id = fields.Many2one(
        "mrp.production",
        string="Work in Progress of",
        readonly=True,
        copy=False,
        index="btree_not_null",
    )
    l10n_ro_wip_reversed = fields.Boolean(readonly=True, copy=False)


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    l10n_ro_warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Warehouse",
        index="btree_not_null",
        help="Warehouse the price difference belongs to.",
    )
