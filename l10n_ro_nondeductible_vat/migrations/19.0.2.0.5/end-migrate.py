# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The 100% non deductible taxes, the fiscal positions of the 50% and
    100% situations (regular purchase taxes to the non deductible ones, for
    the D406 SAF-T codes) and their link to the situations without a fiscal
    position. The setup is idempotent: run again, it links nothing twice."""
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env["res.company"].search([("l10n_ro_accounting", "=", True)])
    companies._l10n_ro_nondeductible_setup()
