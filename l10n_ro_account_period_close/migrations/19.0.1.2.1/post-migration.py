# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The rule is noupdate: give it the domain of the active companies,
    instead of the user's default company."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    rule = env.ref(
        "l10n_ro_account_period_close.l10n_ro_account_period_closing_comp_rule",
        raise_if_not_found=False,
    )
    if rule:
        rule.domain_force = (
            "['|',('company_id','=',False),('company_id','in',company_ids)]"
        )
