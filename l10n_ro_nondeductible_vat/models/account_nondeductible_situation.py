# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare


class AccountNondeductibleSituation(models.Model):
    _inherit = "account.nondeductible.situation"

    vat_nondeductible_percent = fields.Float(
        string="Non Deductible VAT (%)",
        digits=(16, 2),
        help="Share of the VAT of the regular taxes of the document that is "
        "not deductible, e.g. 50 for a car with mixed use. When set, the "
        "adjustment entry takes it out of the deductible VAT (row 24 of the "
        "D300) and books it on the non deductible VAT account with the non deductible "
        "grid (row 24.2). The tax mapping of the fiscal position then only "
        "gives the non deductible tax the VAT is reported with in the D406 "
        "(SAF-T code). Empty: the non deductible taxes of the tax mapping "
        "are booked.",
    )
    vat_account_id = fields.Many2one(
        "account.account",
        string="Non Deductible VAT Account",
        check_company=True,
        help="Account of the non deductible VAT, e.g. 635. Empty: the non "
        "deductible account of the account of the line (e.g. 602 to 602202), "
        "else the non deductible VAT account of the company.",
    )

    vat_on_expense_account = fields.Boolean(
        string="Non Deductible VAT On The Expense Account",
        default=True,
        help="Book the non deductible VAT on the non deductible account set "
        "on the expense account (e.g. 602202 for 6022), like the expense. "
        "Unticked: on the non deductible VAT account of the situation, else "
        "of the company (e.g. 635).",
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

    def _l10n_ro_vat_account(self, account):
        """Account of the non deductible VAT of an expense on ``account``:
        the account of the situation, else the non deductible account of
        ``account`` (when the situation books the VAT there), else the non
        deductible VAT account of the company."""
        self.ensure_one()
        company = self.company_id
        return (
            self.vat_account_id
            or (
                self.vat_on_expense_account and account.l10n_ro_nondeductible_account_id
            )
            or company.l10n_ro_nondeductible_vat_account_id
            or company._l10n_ro_nd_vat_expense_account()
        )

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

    def get_unmapped_accounts(self, accounts):
        """An account with a non deductible account of its own is mapped."""
        return (
            super()
            .get_unmapped_accounts(accounts)
            .filtered(lambda a: not a.l10n_ro_nondeductible_account_id)
        )

    def get_unmapped_taxes(self, taxes):
        self.ensure_one()
        if self._l10n_ro_vat_mode():
            return self.env["account.tax"]
        return super().get_unmapped_taxes(taxes)
