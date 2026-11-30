# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models


class AccountAsset(models.Model):
    _name = "account.asset"
    _inherit = ["account.asset", "l10n.ro.mixin"]

    l10n_ro_asset_category_id = fields.Many2one(
        "l10n.ro.asset.category",
        string="Romania - Asset Category",
        compute="_compute_l10n_ro_asset_category_id",
        store=True,
        readonly=False,
        help="Class of the catalogue of fixed assets, reported in the SAF-T "
        "(D406) assets file. Starts from the profile.",
    )

    @api.depends("profile_id")
    def _compute_l10n_ro_asset_category_id(self):
        for asset in self:
            asset.l10n_ro_asset_category_id = (
                asset.profile_id.l10n_ro_asset_category_id
                or asset.l10n_ro_asset_category_id
            )

    def _get_depreciation_start_date(self, fy):
        """In Romania the depreciation starts the month after the asset is
        put in use. The prorata flag cannot say it: the OCA module forces it
        on every asset depreciated over a number of periods."""
        if self.is_l10n_ro_record and self.date_start:
            return self.date_start + relativedelta(months=1, day=1)
        return super()._get_depreciation_start_date(fy)
