# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).


def post_init_hook(env):
    """Depreciation journal and asset profiles for the Romanian companies."""
    for company in env["res.company"].search([("l10n_ro_accounting", "=", True)]):
        env["account.asset.profile"]._l10n_ro_create_default_profiles(company)
