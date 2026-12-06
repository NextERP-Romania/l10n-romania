# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The non deductible VAT moves from the taxes to the situations: undo
    the tax repartition of 19.0.2.0.1 and give the situations their non
    deductible VAT percent (posted entries are not changed)."""
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env["res.company"].search([("l10n_ro_accounting", "=", True)])
    companies._l10n_ro_nd_revert_taxes()
    companies._l10n_ro_nondeductible_setup()
