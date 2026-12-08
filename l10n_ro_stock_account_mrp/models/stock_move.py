# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class StockMove(models.Model):
    _inherit = "stock.move"

    l10n_ro_production_cost = fields.Float(
        string="Actual Production Cost",
        copy=False,
        readonly=True,
        help="Actual cost of a finished product valued at standard price: "
        "components, work centers and extra cost.",
    )
    l10n_ro_cost_charged = fields.Boolean(
        copy=False,
        help="Technical: this consumption is already in the actual cost of a "
        "finished product.",
    )
    l10n_ro_wip_move_id = fields.Many2one(
        "account.move",
        string="Work in Progress Entry",
        copy=False,
        readonly=True,
        index="btree_not_null",
    )

    def _action_done(self, cancel_backorder=False):
        res = super()._action_done(cancel_backorder=cancel_backorder)
        if not self.env.context.get("l10n_ro_wip_skip"):
            productions = res.filtered(
                lambda m: m.state == "done" and m.raw_material_production_id
            ).raw_material_production_id
            for production in productions.filtered(
                lambda p: p.state not in ("done", "cancel")
            ):
                production._l10n_ro_wip_update()
        return res
