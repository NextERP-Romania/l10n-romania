# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    l10n_ro_nondeductible_situation_id = fields.Many2one(
        "l10n.ro.nondeductible.situation",
        string="Romania - Non Deductible Situation",
        compute="_compute_l10n_ro_nondeductible_situation_id",
        store=True,
        readonly=False,
        precompute=True,
        check_company=True,
        domain="[('usage', 'in', ('stock', 'all'))]",
        help="Goods given away free of charge: the delivery collects the VAT "
        "on their cost through a self-invoice.",
    )

    @api.depends("product_id")
    def _compute_l10n_ro_nondeductible_situation_id(self):
        for line in self:
            situation = line.product_id.with_company(
                line.company_id
            ).l10n_ro_nondeductible_situation_id
            if situation.usage not in ("stock", "all"):
                situation = line.l10n_ro_nondeductible_situation_id
            line.l10n_ro_nondeductible_situation_id = situation

    def _prepare_procurement_values(self):
        values = super()._prepare_procurement_values()
        if self.l10n_ro_nondeductible_situation_id:
            values["l10n_ro_nondeductible_situation_id"] = (
                self.l10n_ro_nondeductible_situation_id.id
            )
        return values
