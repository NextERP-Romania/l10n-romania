# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class AccountAccount(models.Model):
    _inherit = "account.account"

    l10n_ro_nondeductible_account_id = fields.Many2one(
        "account.account",
        string="Non Deductible Account",
        help="Account of the non deductible VAT of the expenses booked on this "
        "account, e.g. 602202 for 602. Used when the non deductible situation "
        "has no account of its own.",
    )
