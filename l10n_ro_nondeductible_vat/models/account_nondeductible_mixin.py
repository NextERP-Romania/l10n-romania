# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import Command, api, models


class AccountNondeductibleMixin(models.AbstractModel):
    _inherit = "account.nondeductible.mixin"

    @api.model
    def _nondeductible_tax_split(self, situation, taxes):
        # With a non deductible VAT percent the VAT is booked by
        # ``_l10n_ro_vat_vals``, not by swapping the taxes.
        if situation._l10n_ro_vat_mode():
            return []
        return super()._nondeductible_tax_split(situation, taxes)

    @api.model
    def _l10n_ro_vat_parts(self, situation, base, taxes, company):
        """``[(repartition line, non deductible VAT)]``: the non deductible
        percent of the VAT deducted (tax lines in the tax closing) of the
        regular ``taxes`` on ``base``, signed as the base."""
        result = []
        if not situation._l10n_ro_vat_mode() or not base:
            return result
        currency = company.currency_id
        rep_obj = self.env["account.tax.repartition.line"]
        for tax in taxes.filtered(lambda t: t.amount_type != "fixed"):
            res = tax.compute_all(
                abs(base), currency=currency, handle_price_include=False
            )
            for line in res["taxes"]:
                rep = rep_obj.browse(line["tax_repartition_line_id"])
                if not rep.use_in_tax_closing:
                    continue
                amount = currency.round(
                    line["amount"] * situation.vat_nondeductible_percent / 100
                )
                if not currency.is_zero(amount):
                    result.append((rep, amount if base > 0 else -amount))
        return result

    @api.model
    def _nondeductible_vat(self, situation, base, taxes, company):
        amount = super()._nondeductible_vat(situation, base, taxes, company)
        return amount + sum(
            vat
            for _rep, vat in self._l10n_ro_vat_parts(situation, base, taxes, company)
        )

    @api.model
    def _nondeductible_adjustment_vals(self, situation, account, base, taxes, **kw):
        """The non deductible VAT out of the deductible VAT account and grid
        (4426, row 24) onto the non deductible VAT account (see
        ``_l10n_ro_vat_account`` of the situation) with the non deductible
        grid (row 24.2)."""
        vals = super()._nondeductible_adjustment_vals(
            situation, account, base, taxes, **kw
        )
        if not account:
            return vals
        company = situation.company_id
        dest = situation._l10n_ro_vat_account(account)
        for rep, vat in self._l10n_ro_vat_parts(situation, base, taxes, company):
            vals += [
                dict(
                    kw,
                    account_id=rep.account_id.id,
                    balance=-vat,
                    tax_ids=[Command.clear()],
                    tax_tag_ids=[Command.set(rep.tag_ids.ids)],
                ),
                dict(
                    kw,
                    account_id=dest.id,
                    balance=vat,
                    tax_ids=[Command.clear()],
                    tax_tag_ids=[Command.set(company._l10n_ro_nd_tag(rep.tag_ids).ids)],
                ),
            ]
        return vals
