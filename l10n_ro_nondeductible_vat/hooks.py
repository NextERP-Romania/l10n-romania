# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).


def post_init_hook(env):
    companies = env["res.company"].search([("l10n_ro_accounting", "=", True)])
    companies._l10n_ro_nondeductible_setup()
