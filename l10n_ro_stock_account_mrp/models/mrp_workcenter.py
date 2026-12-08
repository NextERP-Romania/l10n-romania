# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models


class MrpWorkcenter(models.Model):
    _inherit = "mrp.workcenter"

    l10n_ro_operating_cost_hour = fields.Float(
        string="Operating Cost per Hour",
        tracking=True,
        help="Running cost of the work center: energy, maintenance, "
        "depreciation of the machine.",
    )
    l10n_ro_overhead_cost_hour = fields.Float(
        string="Overhead Cost per Hour",
        tracking=True,
        help="Share of the indirect production costs absorbed per hour. "
        "Set it from the budgeted overhead divided by the normal hours and "
        "review it periodically; a new rate applies to the work orders "
        "finished after the change.",
    )
    # No default: a default counts as a given value and skips the compute.
    costs_hour = fields.Float(
        default=None,
        compute="_compute_costs_hour",
        store=True,
        readonly=False,
        precompute=True,
    )

    @api.depends("l10n_ro_operating_cost_hour", "l10n_ro_overhead_cost_hour")
    def _compute_costs_hour(self):
        for workcenter in self:
            workcenter.costs_hour = (
                workcenter.l10n_ro_operating_cost_hour
                + workcenter.l10n_ro_overhead_cost_hour
            )
