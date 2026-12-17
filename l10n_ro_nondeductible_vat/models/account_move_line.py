# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, models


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

    def _nondeductible_applies(self):
        """The non deductible VAT booked with a payment of a bill with VAT on
        payment is an expense of that payment (see
        ``account.partial.reconcile``)."""
        self.ensure_one()
        return super()._nondeductible_applies() or bool(
            self.display_type == "product"
            and self.move_id.tax_cash_basis_origin_move_id
        )

    def _l10n_ro_vat_parts(self, situation, base, taxes, company):
        """A bill line books no non deductible VAT for its VAT on payment
        taxes: that VAT is not deducted until the bill is paid, and the
        non deductible part of each payment is booked with its cash basis
        entry (``account.partial.reconcile``)."""
        if self:
            taxes = taxes.filtered(lambda t: t.tax_exigibility != "on_payment")
        return super()._l10n_ro_vat_parts(situation, base, taxes, company)

    @api.model
    def _l10n_ro_saft_tax_map(self, line_ids):
        """``{(line id, tax id): non deductible tax}`` of the base lines among
        ``line_ids`` with a situation giving a non deductible VAT percent:
        the tax mapped by the fiscal position of the situation (e.g. 21% to
        21% ND 50%). The D406 reports their VAT with the SAF-T code of the
        non deductible tax; the bill, its adjustment entry and the D300 are
        not changed. Read by the D406 of the Romanian enterprise
        localization."""
        result = {}
        lines = self.browse(line_ids).filtered(
            lambda line: (
                line.nondeductible_situation_id
                and not line.tax_repartition_line_id
                and line.tax_ids
            )
        )
        for line in lines:
            situation = line.nondeductible_situation_id
            position = situation.fiscal_position_id
            if not (position and situation._l10n_ro_vat_mode()):
                continue
            for tax in line.tax_ids:
                nd_tax = position.map_tax(tax)
                if len(nd_tax) == 1 and nd_tax != tax:
                    result[line.id, tax.id] = nd_tax
        return result
