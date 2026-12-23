# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare


class AccountNondeductibleSituation(models.Model):
    _inherit = "account.nondeductible.situation"

    vat_nondeductible_percent = fields.Float(
        string="Non Deductible VAT (%)",
        digits=(16, 2),
        help="Share of the VAT of the regular taxes of the document that is "
        "not deductible, e.g. 50 for a car with mixed use. When set, the "
        "adjustment entry books this share of the base back with the regular "
        "tax and again with the regular tax marked non deductible: its VAT "
        "goes to the non deductible VAT account (row 24.2 of the D300), the "
        "D406 reports it with the non deductible SAF-T code of the regular "
        "tax. Empty: the non deductible taxes of the tax mapping of the "
        "fiscal position are booked on the whole base.",
    )
    vat_account_id = fields.Many2one(
        "account.account",
        string="Non Deductible VAT Account",
        check_company=True,
        help="Account of the non deductible VAT, e.g. 635. Empty: the non "
        "deductible account of the account of the line (e.g. 602 to 602202), "
        "else the non deductible VAT account of the company.",
    )

    vat_account_mode = fields.Selection(
        [
            ("nondeductible", "Non Deductible VAT Account"),
            ("expense_nondeductible", "Expense And Non Deductible VAT Account"),
        ],
        string="Non Deductible VAT Booking",
        required=True,
        default="nondeductible",
        help="Non Deductible VAT Account: the whole non deductible VAT goes "
        "to the non deductible VAT account (of the situation, else of the "
        "company, e.g. 635).\n"
        "Expense And Non Deductible VAT Account: the non deductible share of "
        "the expense (e.g. 50% for a car) of the non deductible VAT goes to "
        "the non deductible account of the expense account (e.g. 602202), "
        "the rest to the non deductible VAT account.",
    )

    @api.constrains("vat_nondeductible_percent")
    def _check_vat_nondeductible(self):
        for situation in self:
            percent = situation.vat_nondeductible_percent
            if (
                float_compare(percent, 0, precision_digits=2) < 0
                or float_compare(percent, 100, precision_digits=2) > 0
            ):
                raise ValidationError(
                    self.env._("A percent must be between 0 and 100.")
                )

    def _l10n_ro_vat_mode(self):
        """Whether the non deductible VAT is given by the percent of the
        situation (not by the non deductible taxes of the tax mapping)."""
        self.ensure_one()
        return bool(
            self.vat_treatment == "nondeductible"
            and float_compare(self.vat_nondeductible_percent, 0, precision_digits=2) > 0
        )

    def _l10n_ro_vat_account(self):
        """Non deductible VAT account: of the situation, else of the
        company (635)."""
        self.ensure_one()
        company = self.company_id
        return (
            self.vat_account_id
            or company.l10n_ro_nondeductible_vat_account_id
            or company._l10n_ro_nd_vat_expense_account()
        )

    def _l10n_ro_vat_split(self, account, amount):
        """``[(account, amount)]`` of the non deductible VAT ``amount`` of
        an expense on ``account``: all on the non deductible VAT account, or
        (``expense_nondeductible``) the non deductible share of the expense
        on the non deductible account of ``account`` and the rest on the non
        deductible VAT account."""
        self.ensure_one()
        vat_account = self._l10n_ro_vat_account()
        expense_account = account.l10n_ro_nondeductible_account_id
        if self.vat_account_mode != "expense_nondeductible" or not expense_account:
            return [(vat_account, amount)]
        currency = self.company_id.currency_id
        on_expense = currency.round(amount * self._get_expense_percent() / 100)
        return [
            (acc, part)
            for acc, part in (
                (expense_account, on_expense),
                (vat_account, amount - on_expense),
            )
            if not currency.is_zero(part)
        ]

    def _map_expense_account(self, account):
        """The non deductible expense goes to the account of the account
        mapping of the fiscal position, else to the non deductible account
        set on the expense account (e.g. 6022 to 602202)."""
        dest = super()._map_expense_account(account)
        if (
            dest == account
            and self.move_expense_account
            and self.company_id.l10n_ro_accounting
            and account.l10n_ro_nondeductible_account_id
        ):
            return account.l10n_ro_nondeductible_account_id
        return dest

    def get_unmapped_taxes(self, taxes):
        """With a non deductible VAT percent the regular taxes are booked
        again as non deductible: nothing to map."""
        self.ensure_one()
        if self._l10n_ro_vat_mode():
            return self.env["account.tax"]
        return super().get_unmapped_taxes(taxes)

    def get_unmapped_accounts(self, accounts):
        """An account with a non deductible account of its own is mapped."""
        return (
            super()
            .get_unmapped_accounts(accounts)
            .filtered(lambda a: not a.l10n_ro_nondeductible_account_id)
        )

    # Booking

    @api.model
    def _l10n_ro_deductible_reps(self, tax, res):
        """``[(repartition line, amount)]`` of the deductible VAT in the
        ``compute_all`` result ``res`` of ``tax``: the tax lines in the tax
        closing with a positive factor (the VAT collected of a reverse charge
        is not touched)."""
        rep_obj = self.env["account.tax.repartition.line"]
        result = []
        for tax_vals in res["taxes"]:
            rep = rep_obj.browse(tax_vals["tax_repartition_line_id"])
            if rep.use_in_tax_closing and rep.factor > 0:
                result.append((rep, tax_vals["amount"]))
        return result

    @api.model
    def _l10n_ro_taxes(self, taxes):
        """The regular ``taxes`` whose VAT a percent of the situation makes
        non deductible: percent VAT taxes (not the other Romanian taxes)."""
        typed = "l10n_ro_tax_type" in taxes._fields
        return taxes.filtered(
            lambda t: t.amount_type == "percent"
            and t.amount > 0
            and (not typed or t.l10n_ro_tax_type in (False, "vat"))
        )

    def _l10n_ro_base_tags(self, tax, nondeductible=False):
        """D300 grids of a base line with ``tax``: those of the tax, or for
        the base marked non deductible the non deductible ones next to them
        (``24_2 - TAX BASE`` next to ``24 - TAX BASE``)."""
        self.ensure_one()
        tags = tax.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "base"
        ).tag_ids
        if nondeductible:
            return self.company_id._l10n_ro_nd_vat_tags(tags, tax, "base") or tags
        return tags

    def _l10n_ro_deductible_vat(self, tax, base):
        """Deductible VAT of ``tax`` on ``base`` (signed like ``base``)."""
        self.ensure_one()
        currency = self.company_id.currency_id
        res = tax.compute_all(abs(base), currency=currency, handle_price_include=False)
        vat = sum(amount for _rep, amount in self._l10n_ro_deductible_reps(tax, res))
        return currency.round(vat if base > 0 else -vat)

    def _l10n_ro_tax_line_vals(
        self,
        tax,
        base,
        account,
        common,
        nondeductible=False,
        expense_account=None,
        vat_account=None,
    ):
        """Tax lines of a base line of ``base`` on ``account`` with ``tax``
        in the adjustment entry: its deductible VAT on the account and grid
        of the tax, or for the line marked ``nondeductible`` on the account(s)
        of the situation (``_l10n_ro_vat_split`` of ``expense_account``) with
        the non deductible grid of the D300 (row 24.2); ``vat_account``
        instead (the asset account of a VAT added to the asset value)."""
        self.ensure_one()
        company = self.company_id
        currency = company.currency_id
        res = tax.compute_all(abs(base), currency=currency, handle_price_include=False)
        vals = []
        for rep, amount in self._l10n_ro_deductible_reps(tax, res):
            amount = currency.round(amount)
            if currency.is_zero(amount):
                continue
            balance = amount if base > 0 else -amount
            if nondeductible:
                tags = company._l10n_ro_nd_vat_tags(rep.tag_ids, tax)
                parts = (
                    [(vat_account, balance)]
                    if vat_account
                    else self._l10n_ro_vat_split(expense_account or account, balance)
                )
            else:
                tags = rep.tag_ids
                parts = [(rep.account_id or account, balance)]
            for target, part in parts:
                vals.append(
                    dict(
                        common,
                        account_id=target.id,
                        balance=part,
                        tax_repartition_line_id=rep.id,
                        tax_tag_ids=[Command.set(tags.ids)],
                        tax_base_amount=base,
                    )
                )
        return vals
