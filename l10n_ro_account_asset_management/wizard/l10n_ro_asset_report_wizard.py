# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from datetime import timedelta

from odoo import api, fields, models


class L10nRoAssetReportWizard(models.TransientModel):
    """Statement of the fixed assets for a period: gross value and
    depreciation at the start, movements of the period and at the end, per
    asset, with the non-deductible depreciation of the period."""

    _name = "l10n.ro.asset.report.wizard"
    _description = "Romania - Fixed Assets Statement"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    date_from = fields.Date(
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(month=1, day=1),
    )
    date_to = fields.Date(required=True, default=fields.Date.context_today)
    profile_ids = fields.Many2many(
        "account.asset.profile",
        string="Profiles",
        help="Empty: all the profiles.",
    )

    @api.model
    def _asset_values(self, asset, date_from, date_to):
        before = date_from - timedelta(days=1)
        lines = asset.depreciation_line_ids
        removal = lines.filtered(lambda line: line.type == "remove")[:1]
        depreciations = lines.filtered(
            lambda line: line.type == "depreciate"
            and (line.move_check or line.init_entry)
        )

        def gross(day):
            if not asset.date_start or asset.date_start > day:
                return 0.0
            if removal and removal.line_date <= day:
                return 0.0
            return asset.purchase_value

        def depreciated(day, until_removal=False):
            if removal and removal.line_date <= day and not until_removal:
                return 0.0
            return sum(d.amount for d in depreciations if d.line_date <= day)

        in_period = depreciations.filtered(
            lambda d: date_from <= d.line_date <= date_to
        )
        removed = removal and date_from <= removal.line_date <= date_to
        return {
            "asset": asset,
            "gross_begin": gross(before),
            "additions": asset.purchase_value
            if asset.date_start and date_from <= asset.date_start <= date_to
            else 0.0,
            "disposals": asset.purchase_value if removed else 0.0,
            "gross_end": gross(date_to),
            "depreciation_begin": depreciated(before),
            "depreciation_period": sum(in_period.mapped("amount")),
            "depreciation_disposals": depreciated(removal.line_date, True)
            if removed
            else 0.0,
            "depreciation_end": depreciated(date_to),
            "net_end": gross(date_to) - depreciated(date_to),
            # With account_nondeductible_asset: the non deductible part.
            "nondeductible_period": sum(in_period.mapped("nondeductible_amount"))
            if "nondeductible_amount" in in_period._fields
            else 0.0,
        }

    def _rows(self):
        self.ensure_one()
        domain = [
            ("company_id", "=", self.company_id.id),
            ("state", "in", ("open", "close", "removed")),
            ("date_start", "<=", self.date_to),
        ]
        if self.profile_ids:
            domain.append(("profile_id", "in", self.profile_ids.ids))
        assets = self.env["account.asset"].search(
            domain, order="profile_id, code, name"
        )
        rows = [self._asset_values(a, self.date_from, self.date_to) for a in assets]
        return [
            row
            for row in rows
            if row["gross_begin"] or row["additions"] or row["gross_end"]
        ]

    def action_print(self):
        self.ensure_one()
        return self.env.ref(
            "l10n_ro_account_asset_management.action_report_l10n_ro_asset"
        ).report_action(self)
