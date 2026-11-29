# Copyright (C) 2021 Dakai Soft SRL
# Copyright (C) 2021 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class AccountTaxRepartitionLineExtend(models.Model):
    _name = "account.tax.repartition.line"
    _inherit = ["account.tax.repartition.line", "l10n.ro.mixin"]

    l10n_ro_exclude_from_stock = fields.Boolean(string="Romania - Exclude From Stock")

    def _l10n_ro_deducted_lines(self):
        """The tax lines that book the deducted VAT.

        A tax line is non-deductible when its grids are the non-deductible
        counterpart of a deductible grid (24_2 - VAT), or when it has no grid
        while other lines of the tax have one (6352 of ``tva_ned_21_50``)."""
        tax_lines = self.filtered(lambda r: r.repartition_type == "tax")
        nondeductible_tags = (
            self.env["account.account.tag"]
            .search([("l10n_ro_nondeductible_tag_id", "!=", False)])
            .l10n_ro_nondeductible_tag_id
        )
        deducted = tax_lines.filtered(
            lambda r: r.tag_ids and not (r.tag_ids & nondeductible_tags)
        )
        return deducted or tax_lines.filtered(
            lambda r: not (r.tag_ids & nondeductible_tags)
        )
