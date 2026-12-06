# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The setup ran only on install: databases upgraded from 19.0.0.x have
    no situations, and the non deductible taxes keep the old repartition.
    The setup is idempotent: it adds what is missing and fixes the
    repartition of the non deductible taxes (posted entries keep theirs)."""
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["res.company"].search(
        [("l10n_ro_accounting", "=", True)]
    )._l10n_ro_nondeductible_setup()
