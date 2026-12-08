# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    l10n_ro_wip_mode = fields.Selection(
        related="company_id.l10n_ro_wip_mode", readonly=False
    )
    l10n_ro_wip_time_only = fields.Boolean(
        compute="_compute_l10n_ro_wip_time_only",
        help="Technical: the work in progress is booked as it is recorded, "
        "but no module takes the components out before the close.",
    )

    @api.depends("l10n_ro_wip_mode")
    def _compute_l10n_ro_wip_time_only(self):
        early = bool(
            self.env["ir.module.module"]
            .sudo()
            .search_count(
                [("name", "=", "mrp_consumption_time"), ("state", "=", "installed")]
            )
        )
        for settings in self:
            settings.l10n_ro_wip_time_only = (
                settings.l10n_ro_wip_mode in ("always", "cross_month") and not early
            )
