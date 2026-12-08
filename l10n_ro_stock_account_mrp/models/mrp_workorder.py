# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models


class MrpWorkorder(models.Model):
    _inherit = "mrp.workorder"

    l10n_ro_overhead_cost_hour = fields.Float(
        string="Overhead Cost per Hour",
        aggregator="avg",
        readonly=True,
        copy=False,
        help="Overhead rate of the work center when the work order was "
        "finished, kept next to the frozen hourly cost.",
    )
    l10n_ro_overhead_cost = fields.Float(
        string="Absorbed Overhead",
        compute="_compute_l10n_ro_overhead_cost",
        store=True,
        help="Overhead included in the cost of the work order: "
        "worked hours x overhead rate.",
    )

    @api.depends("duration", "l10n_ro_overhead_cost_hour")
    def _compute_l10n_ro_overhead_cost(self):
        for workorder in self:
            workorder.l10n_ro_overhead_cost = (
                workorder.duration / 60.0 * workorder.l10n_ro_overhead_cost_hour
            )

    def write(self, vals):
        res = super().write(vals)
        # mrp freezes the hourly cost of the work center on the work order
        # when it is done; freeze its overhead part at the same time.
        if "costs_hour" in vals and "l10n_ro_overhead_cost_hour" not in vals:
            for workcenter, workorders in self.grouped("workcenter_id").items():
                rate = workcenter.l10n_ro_overhead_cost_hour
                workorders.write({"l10n_ro_overhead_cost_hour": rate})
        return res
