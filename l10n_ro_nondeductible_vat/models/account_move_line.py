# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _nondeductible_self_invoice_vat_account(self):
        """In Romania the VAT collected by a self-invoice is an expense with
        other non deductible taxes (6352)."""
        if self.company_id.l10n_ro_accounting:
            account = self.company_id._l10n_ro_nd_account("6352")
            if account:
                return account
        return super()._nondeductible_self_invoice_vat_account()
