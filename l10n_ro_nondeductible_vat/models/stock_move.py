# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import models

EXPENSE_TYPES = ("expense", "expense_depreciation", "expense_direct_cost")

# Romanian stock moves booked as an expense: the exits and their returns.
ND_EXITS = ("consumption", "minus_inventory", "usage_giving")
ND_RETURNS = ("consumption_return", "plus_inventory", "usage_giving_return")


class StockMove(models.Model):
    _inherit = "stock.move"

    def _nondeductible_expense_account(self):
        """With the Romanian stock accounting, the expense account of the
        move: the expense line of its valuation entry, or before it is
        booked the expense account of the product for the move."""
        self.ensure_one()
        if not self.is_l10n_ro_record:
            return super()._nondeductible_expense_account()
        if self.l10n_ro_move_type not in ND_EXITS + ND_RETURNS:
            return self.env["account.account"]
        lines = self.account_move_id.line_ids.filtered(
            lambda line: line.account_id.account_type in EXPENSE_TYPES
        )
        if lines:
            return lines[0].account_id
        accounts = self.product_id.product_tmpl_id.with_context(
            l10n_ro_stock_move=self
        ).get_product_accounts()
        return accounts.get("expense") or self.env["account.account"]

    def _nondeductible_is_exit(self):
        self.ensure_one()
        if not self.is_l10n_ro_record:
            return super()._nondeductible_is_exit()
        return self.l10n_ro_move_type in ND_EXITS

    def _nondeductible_self_invoice_vat_account(self):
        """In Romania the VAT collected by a self-invoice is an expense with
        other non deductible taxes (6352)."""
        if self.company_id.l10n_ro_accounting:
            account = self.company_id._l10n_ro_nd_account("6352")
            if account:
                return account
        return super()._nondeductible_self_invoice_vat_account()
