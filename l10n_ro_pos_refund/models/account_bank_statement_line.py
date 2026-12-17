# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, models


class AccountBankStatementLine(models.Model):
    _inherit = "account.bank.statement.line"

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get("l10n_ro_pos_cash_in_out"):
            for vals in vals_list:
                vals.setdefault("is_l10n_ro_payment_disposal", True)
        return super().create(vals_list)
