# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    l10n_ro_nd_vat_percent = fields.Float(
        string="Non Deductible VAT Percent",
        digits=(16, 2),
        readonly=True,
        help="Set on the base line of an adjustment entry booked again with "
        "the regular tax as non deductible: the percent of non deductible VAT "
        "of its situation. Its VAT is on the non deductible VAT account, the "
        "D406 reports it with the non deductible SAF-T code of the tax.",
    )

    l10n_ro_nd_vat_to_asset = fields.Boolean(
        string="Non Deductible VAT In Asset Value",
        copy=True,
        help="For the purchase of a fixed asset with a non deductible "
        "situation: the non deductible VAT is booked on the account of the "
        "line and added to the value of the asset, e.g. half of the VAT of a "
        "car with mixed use (50% deductible) goes in the value of the car and "
        "is depreciated with it, instead of an expense (635).",
    )

    def _nondeductible_self_invoice_vat_account(self):
        """In Romania the VAT collected by a self-invoice is an expense with
        other non deductible taxes (6352)."""
        if self.company_id.l10n_ro_accounting:
            account = self.company_id._l10n_ro_nd_account("6352")
            if account:
                return account
        return super()._nondeductible_self_invoice_vat_account()

    def _nondeductible_applies(self):
        """The non deductible VAT booked with a payment of a bill with VAT on
        payment is an expense of that payment (see
        ``account.partial.reconcile``)."""
        self.ensure_one()
        return super()._nondeductible_applies() or bool(
            self.display_type == "product"
            and self.move_id.tax_cash_basis_origin_move_id
        )

    def _l10n_ro_nd_taxes(self, situation, taxes):
        """A bill line books no non deductible VAT for its VAT on payment
        taxes: that VAT is not deducted until the bill is paid, and the
        non deductible part of each payment is booked with its cash basis
        entry (``account.partial.reconcile``)."""
        if self:
            taxes = taxes.filtered(lambda t: t.tax_exigibility != "on_payment")
        return super()._l10n_ro_nd_taxes(situation, taxes)

    def _nondeductible_compute_amount(self):
        """A purchase of a fixed asset is not an expense: its non deductible
        part for the profit tax comes with the depreciation (asset
        situation, e.g. the monthly cap of a car).

        A line of the non deductible entry of a payment (VAT on payment)
        brings only the non deductible VAT of its tax, booked as an expense
        of the payment; its base was counted with the bill."""
        self.ensure_one()
        if self.account_id.internal_group == "asset":
            return 0.0
        if not (self.move_id.tax_cash_basis_origin_move_id and self.tax_ids):
            return super()._nondeductible_compute_amount()
        situation = self.nondeductible_situation_id
        currency = self.company_id.currency_id
        vat = sum(
            situation._l10n_ro_deductible_vat(tax, self.balance) for tax in self.tax_ids
        )
        return currency.round(vat * situation._get_vat_expense_percent() / 100)
