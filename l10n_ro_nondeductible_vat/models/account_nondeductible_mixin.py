# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import Command, api, models


class AccountNondeductibleMixin(models.AbstractModel):
    _inherit = "account.nondeductible.mixin"

    @api.model
    def _nondeductible_tax_split(self, situation, taxes):
        # With a non deductible VAT percent only that share of the base is
        # swapped (``_nondeductible_adjustment_vals``), not the whole base.
        if situation._l10n_ro_vat_mode():
            return []
        return super()._nondeductible_tax_split(situation, taxes)

    @api.model
    def _l10n_ro_nd_taxes(self, situation, taxes):
        """Regular ``taxes`` whose VAT the percent of ``situation`` makes
        partly non deductible."""
        if not situation._l10n_ro_vat_mode():
            return self.env["account.tax"]
        return situation._l10n_ro_taxes(taxes)

    @api.model
    def _l10n_ro_nd_share(self, situation, base, company):
        """Part of ``base`` (percent of the situation) booked again as non
        deductible."""
        return company.currency_id.round(
            base * situation.vat_nondeductible_percent / 100
        )

    @api.model
    def _nondeductible_vat(self, situation, base, taxes, company):
        amount = super()._nondeductible_vat(situation, base, taxes, company)
        share = self._l10n_ro_nd_share(situation, base, company)
        for tax in self._l10n_ro_nd_taxes(situation, taxes):
            amount += situation._l10n_ro_deductible_vat(tax, share)
        return amount

    @api.model
    def _nondeductible_adjustment_vals(self, situation, account, base, taxes, **kw):
        """The non deductible share of the base (percent of the situation)
        is booked back with the regular tax and again with the regular tax
        marked non deductible (``l10n_ro_nd_vat_percent``): its VAT goes to
        the non deductible VAT account with row 24.2 of the D300
        (``_nondeductible_adjust_move``), the D406 reports it with the non
        deductible SAF-T code of the tax. With storno accounting the lines
        taken back are negative amounts on the same side.

        The marked base goes to the non deductible expense account first
        (like the expense moved by the situation), a remainder of the
        expense is moved without tax."""
        if not situation._l10n_ro_vat_mode():
            return super()._nondeductible_adjustment_vals(
                situation, account, base, taxes, **kw
            )
        if not account or not base:
            return []
        company = situation.company_id
        currency = company.currency_id
        dest = situation._map_expense_account(account)
        expense = 0.0
        if dest != account:
            expense = currency.round(base * situation._get_expense_percent() / 100)
        share = self._l10n_ro_nd_share(situation, base, company)
        vals = []

        def line(acc, balance, tax=None, marked=False):
            if not currency.is_zero(balance):
                vals.append(
                    dict(
                        kw,
                        account_id=acc.id,
                        balance=balance,
                        tax_ids=[Command.set(tax.ids if tax else [])],
                        l10n_ro_nd_vat_percent=(
                            situation.vat_nondeductible_percent if marked else 0.0
                        ),
                    )
                )

        for tax in self._l10n_ro_nd_taxes(situation, taxes):
            line(account, -share, tax)
            on_dest = share if abs(expense) >= abs(share) else expense
            line(dest, on_dest, tax, marked=True)
            line(account, share - on_dest, tax, marked=True)
            expense -= on_dest
        line(dest, expense)
        line(account, -expense)
        return vals

    def _nondeductible_adjust_move(self, move):
        """The tax lines of the adjustment entry, booked here: the regular
        tax is on both the base taken back and the base marked non
        deductible, which the synchronisation of the taxes would net. The
        marked base and its VAT go to row 24.2 of the D300, the VAT on the
        account(s) of the situation (``_l10n_ro_vat_split``)."""
        move = super()._nondeductible_adjust_move(move)
        situation = self[:1].nondeductible_situation_id
        if not (situation and situation._l10n_ro_vat_mode()):
            return move
        expense_account = self[:1]._nondeductible_expense_account()
        # Lines whose non deductible VAT goes in the value of their asset:
        # it stays on their account.
        asset_accounts = self.env["account.account"]
        if "l10n_ro_nd_vat_to_asset" in self._fields:
            for record in self.filtered("l10n_ro_nd_vat_to_asset"):
                asset_accounts |= record._nondeductible_expense_account()
        commands = [
            Command.delete(line.id)
            for line in move.line_ids.filtered("tax_repartition_line_id")
        ]
        for base_line in move.line_ids.filtered(
            lambda ml: ml.tax_ids and not ml.tax_repartition_line_id
        ):
            nondeductible = bool(base_line.l10n_ro_nd_vat_percent)
            if nondeductible:
                tags = self.env["account.account.tag"]
                for tax in base_line.tax_ids:
                    tags |= situation._l10n_ro_base_tags(tax, nondeductible=True)
                commands.append(
                    Command.update(
                        base_line.id, {"tax_tag_ids": [Command.set(tags.ids)]}
                    )
                )
            common = {
                "name": base_line.name,
                "partner_id": base_line.partner_id.id,
            }
            for tax in base_line.tax_ids:
                commands += [
                    Command.create(vals)
                    for vals in situation._l10n_ro_tax_line_vals(
                        tax,
                        base_line.balance,
                        base_line.account_id,
                        common,
                        nondeductible=nondeductible,
                        expense_account=expense_account,
                        vat_account=(
                            base_line.account_id
                            if base_line.account_id in asset_accounts
                            else None
                        ),
                    )
                ]
        if commands:
            move.with_context(skip_invoice_sync=True, dynamic_unlink=True).write(
                {"line_ids": commands}
            )
        return move
