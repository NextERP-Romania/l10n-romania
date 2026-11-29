# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    l10n_ro_self_invoice = fields.Boolean(
        string="Romania - Self-Invoices",
        help="Sales journal of the self-invoices in the name of the company "
        "(goods given away free of charge): posting one closes its "
        "receivable against the account of its lines (635), so the net "
        "effect is the collected VAT on the non-deductible VAT expense.",
    )
