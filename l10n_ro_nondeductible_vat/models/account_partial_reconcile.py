# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from collections import defaultdict

from odoo import Command, models


class AccountPartialReconcile(models.Model):
    _inherit = "account.partial.reconcile"

    def _create_tax_cash_basis_moves(self):
        """The non deductible VAT of a bill with VAT on payment follows the
        payments: with each cash basis entry, the non deductible percent of
        the situations of its lines moves out of the VAT it deducts (4426,
        row 24) onto the non deductible VAT account (row 24.2), on the date
        of the payment.

        The entry is tied to the partial reconciliation like the cash basis
        entry, so unreconciling the payment reverses both."""
        moves = super()._create_tax_cash_basis_moves()
        for move in moves:
            move._l10n_ro_nd_cash_basis_book()
        return moves


class AccountMove(models.Model):
    _inherit = "account.move"

    def _l10n_ro_nd_cash_basis_lines(self):
        """``{situation: [line values]}`` of the non deductible VAT of the
        cash basis entry ``self``."""
        self.ensure_one()
        origin = self.tax_cash_basis_origin_move_id
        result = defaultdict(list)
        if not (origin and origin.company_id.l10n_ro_accounting):
            return result
        base_lines = origin.invoice_line_ids.filtered(
            lambda line: (
                line.nondeductible_situation_id
                and line.nondeductible_situation_id._l10n_ro_vat_mode()
            )
        )
        if not base_lines:
            return result
        company = self.company_id
        currency = company.currency_id
        for vat_line in self.line_ids.filtered(
            lambda line: (
                line.tax_repartition_line_id
                and line.tax_repartition_line_id.use_in_tax_closing
            )
        ):
            rep = vat_line.tax_repartition_line_id
            tax = rep.tax_id
            if tax.tax_exigibility != "on_payment":
                continue
            # Base of the tax on the bill, and of its lines in a situation.
            taxed = origin.invoice_line_ids.filtered(
                lambda line, t=tax: t in line.tax_ids.flatten_taxes_hierarchy()
            )
            total = sum(abs(line.balance) for line in taxed)
            if currency.is_zero(total):
                continue
            nd_tags = company._l10n_ro_nd_tag(rep.tag_ids)
            for line in base_lines & taxed:
                situation = line.nondeductible_situation_id
                amount = currency.round(
                    vat_line.balance
                    * abs(line.balance)
                    / total
                    * situation.vat_nondeductible_percent
                    / 100
                )
                if currency.is_zero(amount):
                    continue
                common = {
                    "name": line.name,
                    "partner_id": origin.commercial_partner_id.id,
                    "product_id": line.product_id.id,
                    "tax_ids": [Command.clear()],
                }
                result[situation] += [
                    dict(
                        common,
                        account_id=rep.account_id.id,
                        balance=-amount,
                        tax_tag_ids=[Command.set(vat_line.tax_tag_ids.ids)],
                    ),
                    dict(
                        common,
                        account_id=situation._l10n_ro_vat_account(line.account_id).id,
                        balance=amount,
                        tax_tag_ids=[Command.set(nd_tags.ids)],
                        # The non deductible VAT is an expense of the
                        # payment: its non deductible part for the profit
                        # tax is reported in the period of the payment.
                        nondeductible_situation_id=situation.id,
                    ),
                ]
        return result

    def _l10n_ro_nd_cash_basis_book(self):
        """Book the non deductible VAT of the cash basis entry ``self``."""
        self.ensure_one()
        origin = self.tax_cash_basis_origin_move_id
        for situation, lines in self._l10n_ro_nd_cash_basis_lines().items():
            journal = situation.journal_id or self.journal_id
            move_vals = {
                "move_type": "entry",
                "journal_id": journal.id,
                "date": self.date,
                "ref": self.env._("Non deductible - %(ref)s", ref=origin.name or ""),
                "partner_id": origin.commercial_partner_id.id,
                "tax_cash_basis_rec_id": self.tax_cash_basis_rec_id.id,
                "tax_cash_basis_origin_move_id": origin.id,
            }
            move = (
                self.env["account.move"]
                .sudo()
                .create(
                    dict(move_vals, line_ids=[Command.create(vals) for vals in lines])
                )
            )
            if move.company_id.account_storno:
                direction = (
                    1
                    if self.line_ids.filtered("tax_repartition_line_id")[:1].balance
                    >= 0
                    else -1
                )
                move = move._nondeductible_storno(move_vals, direction)
                # The storno rebuild keeps only the accounting values.
                vat_accounts = {vals["account_id"] for vals in lines[::2]}
                move.line_ids.filtered(
                    lambda ml, a=vat_accounts: ml.account_id.id not in a
                ).nondeductible_situation_id = situation
            if self.state == "posted":
                move._post()
