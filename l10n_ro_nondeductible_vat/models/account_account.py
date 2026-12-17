# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class AccountAccount(models.Model):
    _inherit = "account.account"

    l10n_ro_nondeductible_account_id = fields.Many2one(
        "account.account",
        string="Non Deductible Account",
        help="Non deductible account of the expenses booked on this account, "
        "e.g. 602202 for 602. A non deductible situation moves there the non "
        "deductible share of the expense (when its fiscal position does not "
        "map the account) and books there the non deductible VAT (when the "
        "situation has no VAT account of its own).",
    )
