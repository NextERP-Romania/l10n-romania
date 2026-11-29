# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models

PERIOD_MONTHS = {"month": 1, "quarter": 3, "year": 12}


class AccountAssetLine(models.Model):
    _inherit = "account.asset.line"

    l10n_ro_nondeductible_amount = fields.Monetary(
        string="Non Deductible Depreciation",
        compute="_compute_l10n_ro_nondeductible_amount",
        store=True,
        help="Part of the depreciation of this line that is not deductible for "
        "the profit tax (above the monthly cap or not used for the business), "
        "from the deductibility rule of the asset at the date of the line. "
        "Reported in the profit tax return (D101).",
    )

    l10n_ro_nondeductible_posted = fields.Monetary(
        string="Non Deductible Depreciation When Posted",
        copy=False,
        readonly=True,
    )
    l10n_ro_nondeductible_locked = fields.Boolean(copy=False, readonly=True)

    @api.depends(
        "move_id",
        "l10n_ro_nondeductible_locked",
        "l10n_ro_nondeductible_posted",
        "amount",
        "line_date",
        "type",
        "asset_id.method_period",
        "asset_id.l10n_ro_deductibility_ids.date_from",
        "asset_id.l10n_ro_deductibility_ids.monthly_cap",
        "asset_id.l10n_ro_deductibility_ids.deductible_percent",
    )
    def _compute_l10n_ro_nondeductible_amount(self):
        for line in self:
            if line.move_id and line.l10n_ro_nondeductible_locked:
                # Posted with the rule of its date: a later rule only changes
                # the depreciation lines still to come.
                line.l10n_ro_nondeductible_amount = line.l10n_ro_nondeductible_posted
                continue
            amount = 0.0
            if line.type == "depreciate" and line.amount > 0 and line.line_date:
                rule = line.asset_id._l10n_ro_deductibility_rule(line.line_date)
                if rule:
                    deductible = line.amount
                    if rule.monthly_cap:
                        months = PERIOD_MONTHS.get(line.asset_id.method_period, 1)
                        deductible = min(deductible, rule.monthly_cap * months)
                    deductible *= rule.deductible_percent / 100
                    amount = line.currency_id.round(max(line.amount - deductible, 0))
            line.l10n_ro_nondeductible_amount = amount

    def create_move(self):
        for line in self.filtered(lambda line: not line.l10n_ro_nondeductible_locked):
            line.write(
                {
                    "l10n_ro_nondeductible_posted": line.l10n_ro_nondeductible_amount,
                    "l10n_ro_nondeductible_locked": True,
                }
            )
        return super().create_move()

    def unlink_move(self):
        res = super().unlink_move()
        self.write({"l10n_ro_nondeductible_locked": False})
        return res
