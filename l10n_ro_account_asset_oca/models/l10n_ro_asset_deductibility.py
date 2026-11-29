# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class L10nRoAssetDeductibility(models.Model):
    """Fiscal deductibility of the depreciation of an asset from a date.

    The depreciation is booked in full; the part above the monthly cap, or
    the share not used for the business, is a non-deductible expense of the
    profit tax return. A new line changes the rule for the depreciation lines
    from its date on; posted lines keep the rule they were posted with."""

    _name = "l10n.ro.asset.deductibility"
    _description = "Romania - Asset Depreciation Deductibility"
    _order = "date_from, id"

    asset_id = fields.Many2one("account.asset", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="asset_id.company_id", store=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_from = fields.Date(string="From", required=True, default=fields.Date.today)
    monthly_cap = fields.Monetary(
        string="Monthly Deductible Cap",
        help="Depreciation deductible per month at most, e.g. 1,500 lei for a "
        "car. 0: no cap.",
    )
    deductible_percent = fields.Float(
        string="Deductible %",
        default=100.0,
        help="Share of the (capped) depreciation that is deductible, e.g. 50% "
        "for a car with mixed use.",
    )
    note = fields.Char(
        help="Why the rule changes, e.g. the car is now used only for the business."
    )
