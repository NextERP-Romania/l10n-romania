# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import models


class AccountAssetRemove(models.TransientModel):
    _inherit = "account.asset.remove"

    def _residual_value_regime_countries(self):
        """Romania books the removal on the residual value: accumulated
        depreciation = asset (281x = 21x) and the value not depreciated on the
        expense of the disposed assets (6583 = 21x); the sale is invoiced
        apart (7583)."""
        return super()._residual_value_regime_countries() + ["RO"]
