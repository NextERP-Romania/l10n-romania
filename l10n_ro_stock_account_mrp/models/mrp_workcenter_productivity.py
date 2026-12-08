# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models


class MrpWorkcenterProductivity(models.Model):
    _inherit = "mrp.workcenter.productivity"

    l10n_ro_wip_move_id = fields.Many2one(
        "account.move",
        string="Work in Progress Entry",
        copy=False,
        readonly=True,
        index="btree_not_null",
    )

    def _l10n_ro_wip_value(self):
        """Work center cost of the time, plus the employee cost when the
        time carries one."""
        self.ensure_one()
        workorder = self.workorder_id
        rate = workorder.costs_hour or workorder.workcenter_id.costs_hour
        value = self.duration / 60.0 * rate
        if "employee_cost" in self._fields:
            value += self.duration / 60.0 * (self.employee_cost or 0.0)
        return value

    def _l10n_ro_wip_trigger(self):
        if self.env.context.get("l10n_ro_wip_skip"):
            return
        productions = self.filtered("date_end").workorder_id.production_id
        for production in productions.filtered(
            lambda p: p.state not in ("done", "cancel")
        ):
            production._l10n_ro_wip_update()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._l10n_ro_wip_trigger()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "date_end" in vals or "duration" in vals:
            self._l10n_ro_wip_trigger()
        return res
