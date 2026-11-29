# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class AccountAsset(models.Model):
    _name = "account.asset"
    _inherit = ["account.asset", "l10n.ro.mixin"]

    l10n_ro_deductibility_ids = fields.One2many(
        "l10n.ro.asset.deductibility",
        "asset_id",
        string="Romania - Depreciation Deductibility",
        copy=True,
        help="Fiscal deductibility of the depreciation, from each date: monthly "
        "cap and deductible share. Empty: the depreciation is deductible.",
    )

    l10n_ro_saft_class = fields.Char(
        string="Romania - SAF-T Asset Class",
        compute="_compute_l10n_ro_saft_class",
        store=True,
        readonly=False,
        help="Class of the catalogue of fixed assets, reported in the SAF-T "
        "(D406) assets file. Starts from the profile.",
    )

    @api.depends("profile_id")
    def _compute_l10n_ro_saft_class(self):
        for asset in self:
            asset.l10n_ro_saft_class = (
                asset.profile_id.l10n_ro_saft_class or asset.l10n_ro_saft_class
            )

    def _get_depreciation_start_date(self, fy):
        """In Romania the depreciation starts the month after the asset is
        put in use. The prorata flag cannot say it: the OCA module forces it
        on every asset depreciated over a number of periods."""
        if self.is_l10n_ro_record and self.date_start:
            return self.date_start + relativedelta(months=1, day=1)
        return super()._get_depreciation_start_date(fy)

    def _l10n_ro_deductibility_rule(self, date):
        """The deductibility rule in force on ``date``."""
        self.ensure_one()
        rules = self.l10n_ro_deductibility_ids.filtered(
            lambda rule: rule.date_from <= date
        )
        return rules.sorted("date_from")[-1:]

    def _l10n_ro_default_deductibility(self):
        self.ensure_one()
        profile = self.profile_id
        if not profile or (
            not profile.l10n_ro_deductible_monthly_cap
            and profile.l10n_ro_deductible_percent == 100
        ):
            return []
        return [
            (
                0,
                0,
                {
                    "date_from": self.date_start or fields.Date.context_today(self),
                    "monthly_cap": profile.l10n_ro_deductible_monthly_cap,
                    "deductible_percent": profile.l10n_ro_deductible_percent,
                },
            )
        ]

    @api.onchange("profile_id")
    def _onchange_l10n_ro_deductibility_profile(self):
        for asset in self.filtered(lambda a: not a.l10n_ro_deductibility_ids):
            asset.l10n_ro_deductibility_ids = asset._l10n_ro_default_deductibility()

    @api.model_create_multi
    def create(self, vals_list):
        assets = super().create(vals_list)
        for asset in assets.filtered(lambda a: not a.l10n_ro_deductibility_ids):
            rules = asset._l10n_ro_default_deductibility()
            if rules:
                asset.l10n_ro_deductibility_ids = rules
        return assets
