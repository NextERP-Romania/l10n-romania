# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class StockPickingType(models.Model):
    _inherit = "stock.picking.type"

    l10n_ro_nondeductible_situation_id = fields.Many2one(
        "l10n.ro.nondeductible.situation",
        string="Romania - Non Deductible Situation",
        check_company=True,
        domain="[('usage', 'in', ('stock', 'all'))]",
        help="Set on the moves of this operation type, e.g. a consumption "
        "for non-deductible purposes.",
    )
