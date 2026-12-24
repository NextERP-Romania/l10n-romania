# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """No non deductible taxes any more: the adjustment entry books the non
    deductible share with the regular tax, marked non deductible. The copies
    of the non deductible taxes are archived, the situations leave the
    fiscal positions of 50% and 100%. Posted entries are not changed."""
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env["res.company"].search([("l10n_ro_accounting", "=", True)])
    companies._l10n_ro_nd_revert_taxes()
    companies._l10n_ro_nondeductible_setup()
