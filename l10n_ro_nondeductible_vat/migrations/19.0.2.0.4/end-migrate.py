# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The self-invoice journal (AUTOF) becomes a Customer Auto Invoicing
    journal of the company, with its numbering decision line.

    End migration: the Romanian accounting modules that define the journal
    fields and the numbering decisions do not depend on this module and may
    be loaded after it; at the end of the upgrade they are all in the
    registry. The setup is idempotent (no duplicates of a journal fixed by
    hand)."""
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env["res.company"].search([("l10n_ro_accounting", "=", True)])
    companies._l10n_ro_nondeductible_setup()
