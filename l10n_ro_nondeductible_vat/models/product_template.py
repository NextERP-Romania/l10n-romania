# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    l10n_ro_nondeductible_situation_id = fields.Many2one(
        "l10n.ro.nondeductible.situation",
        string="Romania - Non Deductible Situation",
        company_dependent=True,
        help="Set on the vendor bill lines of this product (e.g. fuel for a "
        "car with mixed use) or, for a stock situation, on the sale order "
        "lines (goods given away free of charge).",
    )
