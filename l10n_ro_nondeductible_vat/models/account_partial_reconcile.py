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

    def _nondeductible_storno_line_vals(self, line):
        """The storno rebuild keeps the non deductible mark and situation."""
        vals = super()._nondeductible_storno_line_vals(line)
        if line.l10n_ro_nd_vat_percent:
            vals["l10n_ro_nd_vat_percent"] = line.l10n_ro_nd_vat_percent
        if line.nondeductible_situation_id:
            vals["nondeductible_situation_id"] = line.nondeductible_situation_id.id
        return vals

    def _l10n_ro_nd_cash_basis_lines(self):
        """``{situation: [line values]}`` of the non deductible VAT of the
        cash basis entry ``self``: the non deductible percent of the base
        paid of each bill line in a situation, booked back with its VAT on
        payment tax and again with the same tax marked non deductible. The entry
        has no payable, so its VAT is exigible at once: 4426 (row 24) back,
        the non deductible VAT (row 24.2), each with its SAF-T code."""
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
            tax = vat_line.tax_repartition_line_id.tax_id
            if tax.tax_exigibility != "on_payment" or not tax.amount:
                continue
            # Base of the tax on the bill, and of its lines in a situation.
            taxed = origin.invoice_line_ids.filtered(
                lambda line, t=tax: t in line.tax_ids.flatten_taxes_hierarchy()
            )
            total = sum(abs(line.balance) for line in taxed)
            if currency.is_zero(total):
                continue
            # Base paid by this payment.
            paid = vat_line.balance * 100 / tax.amount
            for line in base_lines & taxed:
                situation = line.nondeductible_situation_id
                if not situation._l10n_ro_taxes(tax):
                    continue
                share = currency.round(
                    paid
                    * abs(line.balance)
                    / total
                    * situation.vat_nondeductible_percent
                    / 100
                )
                if currency.is_zero(share):
                    continue
                common = {
                    "name": line.name,
                    "partner_id": origin.commercial_partner_id.id,
                    "product_id": line.product_id.id,
                }
                result[situation] += self._l10n_ro_nd_taxed_lines(
                    situation, tax, -share, line.account_id, common
                ) + self._l10n_ro_nd_taxed_lines(
                    situation,
                    tax,
                    share,
                    line.account_id,
                    # The non deductible VAT is an expense of the payment:
                    # its non deductible part for the profit tax is reported
                    # in the period of the payment.
                    dict(common, nondeductible_situation_id=situation.id),
                    nondeductible=True,
                )
        return result

    def _l10n_ro_nd_taxed_lines(
        self, situation, tax, base, account, common, nondeductible=False
    ):
        """Base line of ``base`` on ``account`` with ``tax`` and its tax
        lines, computed here: the entry is created while reconciling, where
        the tax lines are not synchronised. The VAT is exigible with the
        payment, so the tax lines go to the final account of their tax (not
        the transition account), the VAT of the base marked ``nondeductible``
        to the account(s) of the situation. ``common`` (the situation) goes
        on the base line."""
        vals = [
            dict(
                common,
                account_id=account.id,
                balance=base,
                tax_ids=[Command.set(tax.ids)],
                # The grids of the repartition lines: a VAT on payment tax
                # gives none in ``compute_all`` (they go on its cash basis
                # entry), and this entry is exigible.
                # The grids of the repartition lines: a VAT on payment tax
                # gives none in ``compute_all`` (they go on its cash basis
                # entry), and this entry is exigible.
                tax_tag_ids=[
                    Command.set(situation._l10n_ro_base_tags(tax, nondeductible).ids)
                ],
                l10n_ro_nd_vat_percent=(
                    situation.vat_nondeductible_percent if nondeductible else 0.0
                ),
            )
        ]
        common = {k: v for k, v in common.items() if k != "nondeductible_situation_id"}
        return vals + situation._l10n_ro_tax_line_vals(
            tax, base, account, common, nondeductible=nondeductible
        )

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
            }
            # Linked to the cash basis entry once its tax lines are computed:
            # the taxes of a cash basis entry are not synchronised.
            link_vals = {
                "tax_cash_basis_rec_id": self.tax_cash_basis_rec_id.id,
                "tax_cash_basis_origin_move_id": origin.id,
            }
            # Created out of the reconciliation context, which skips the
            # computation of the tax lines.
            move = (
                self.env["account.move"]
                .sudo()
                .with_context(skip_invoice_sync=True)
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
            move.with_context(skip_invoice_sync=True).write(link_vals)
            if self.state == "posted":
                move._post()
