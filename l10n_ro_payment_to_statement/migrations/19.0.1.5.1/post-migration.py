# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Carry the balances over in the registers 19.0.1.5.0 left alone.

    It took for declared the ending balance odoo set when a register was
    made with its first line, a refund or a bank deposit from the till.
    See account.bank.statement._l10n_ro_never_declared for the ending
    balances which follow the lines from now on.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    changed = env["account.bank.statement"]._l10n_ro_repair_registers()
    for journal in changed.journal_id:
        _logger.info(
            "Cash register %s: balances carried over in %s register(s)",
            journal.code,
            len(changed.filtered(lambda register, j=journal: register.journal_id == j)),
        )
