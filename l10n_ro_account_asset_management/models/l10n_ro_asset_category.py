# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models


class L10nRoAssetCategory(models.Model):
    """Class of the Romanian catalogue of fixed assets (HG 2139/2004), with
    its normal useful life, reported in the SAF-T (D406) assets file."""

    _name = "l10n.ro.asset.category"
    _description = "Romania - Fixed Asset Category"
    _order = "code"
    _rec_names_search = ["code", "name"]

    code = fields.Char(required=True)
    name = fields.Char(required=True, translate=True)
    depreciation_min = fields.Integer(string="Minimum Useful Life (Years)")
    depreciation_max = fields.Integer(string="Maximum Useful Life (Years)")
    active = fields.Boolean(default=True)

    _code_unique = models.Constraint(
        "unique(code)", "The code of the asset category must be unique."
    )

    @api.depends("code", "name")
    def _compute_display_name(self):
        for category in self:
            category.display_name = f"{category.code} {category.name}"
