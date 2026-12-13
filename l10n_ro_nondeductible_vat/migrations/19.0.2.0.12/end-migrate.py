# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The new standard situation (VAT not deductible, expense deductible)
    and its name in the installed languages."""
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env["res.company"].search([("l10n_ro_accounting", "=", True)])
    companies._l10n_ro_nondeductible_setup()
    companies._l10n_ro_nd_translate_situations()
