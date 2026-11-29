# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models

# Standard Romanian asset profiles: (name, asset, accumulated depreciation,
# SAF-T class of the catalogue of fixed assets)
RO_PROFILES = [
    ("Constructions", "212", "2812", "1"),
    ("Technical installations and machines", "2131", "2813", "2.1"),
    ("Measuring and control devices", "2132", "2813", "2.2"),
    ("Means of transport", "2133", "2813", "2.3"),
    ("Furniture and office equipment", "214", "2814", "3"),
    ("Software", "208", "2808", ""),
]


class AccountAssetProfile(models.Model):
    _inherit = "account.asset.profile"

    l10n_ro_deductible_monthly_cap = fields.Monetary(
        string="Romania - Monthly Deductible Cap",
        currency_field="l10n_ro_currency_id",
        help="Default cap of the deductible depreciation per month for the "
        "assets of this profile, e.g. 1,500 lei for cars. 0: no cap.",
    )
    l10n_ro_deductible_percent = fields.Float(
        string="Romania - Deductible %",
        default=100.0,
        help="Default deductible share of the depreciation, e.g. 50% for cars "
        "with mixed use.",
    )
    l10n_ro_currency_id = fields.Many2one(related="company_id.currency_id")
    l10n_ro_saft_class = fields.Char(
        string="Romania - SAF-T Asset Class",
        help="Class of the catalogue of fixed assets (e.g. 2.3.2.1.1), reported "
        "as the valuation class of the assets in the SAF-T (D406) assets file.",
    )

    @api.model
    def _l10n_ro_account(self, company, code):
        return self.env["account.account"].search(
            [("code", "=like", f"{code}%"), ("company_ids", "in", company.ids)],
            order="code",
            limit=1,
        )

    @api.model
    def _l10n_ro_create_default_profiles(self, company):
        """Depreciation journal (AMORT) and the standard profiles: linear,
        monthly, starting the month after the asset is put in use. Existing
        profiles are left alone."""
        journal = self.env["account.journal"].search(
            [("company_id", "=", company.id), ("code", "=", "AMORT")], limit=1
        )
        if not journal:
            journal = self.env["account.journal"].create(
                {
                    "name": self.env._("Depreciation"),
                    "code": "AMORT",
                    "type": "general",
                    "company_id": company.id,
                }
            )
        expense = self._l10n_ro_account(company, "6811")
        residual = self._l10n_ro_account(company, "6583")
        profiles = self.browse()
        for name, asset_code, depreciation_code, saft_class in RO_PROFILES:
            asset_account = self._l10n_ro_account(company, asset_code)
            depreciation_account = self._l10n_ro_account(company, depreciation_code)
            if not (asset_account and depreciation_account and expense):
                continue
            if self.search_count(
                [
                    ("company_id", "=", company.id),
                    ("account_asset_id", "=", asset_account.id),
                ]
            ):
                continue
            profiles |= self.create(
                {
                    "name": self.env._(name),
                    "company_id": company.id,
                    "journal_id": journal.id,
                    "account_asset_id": asset_account.id,
                    "account_depreciation_id": depreciation_account.id,
                    "account_expense_depreciation_id": expense.id,
                    "account_residual_value_id": residual.id,
                    "l10n_ro_saft_class": saft_class,
                    "method": "linear",
                    "method_time": "number",
                    "method_period": "month",
                    "method_number": 60,
                }
            )
        return profiles
