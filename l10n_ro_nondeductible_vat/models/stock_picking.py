# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    l10n_ro_self_invoice_count = fields.Integer(
        compute="_compute_l10n_ro_self_invoice_count",
        string="Romania - Self-Invoices",
    )

    @api.depends("move_ids.l10n_ro_self_invoice_id")
    def _compute_l10n_ro_self_invoice_count(self):
        for picking in self:
            picking.l10n_ro_self_invoice_count = len(
                picking.move_ids.l10n_ro_self_invoice_id
            )

    def action_view_l10n_ro_self_invoices(self):
        """Self-invoices that collect the VAT of the goods given away."""
        self.ensure_one()
        invoices = self.move_ids.l10n_ro_self_invoice_id
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_move_out_invoice_type"
        )
        if len(invoices) == 1:
            action.update(
                {
                    "views": [(self.env.ref("account.view_move_form").id, "form")],
                    "res_id": invoices.id,
                }
            )
        else:
            action["domain"] = [("id", "in", invoices.ids)]
        action["context"] = {"create": False}
        return action
