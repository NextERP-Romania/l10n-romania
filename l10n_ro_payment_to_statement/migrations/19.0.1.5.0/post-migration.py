# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Carry the balances over in the cash registers kept so far.

    A register was opened empty for its first payment, so it ended with 0
    and handed 0 over to the next day. Its ending balance follows its lines
    from now on; a register whose ending balance is 0 was never declared by
    anyone and follows them too.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    statement_obj = env["account.bank.statement"]
    journals = env["account.journal"].search(
        [("type", "=", "cash"), ("l10n_ro_auto_statement", "=", True)]
    )
    for journal in journals:
        if not journal.company_id._check_is_l10n_ro_record():
            continue
        registers = statement_obj.search(
            [
                ("journal_id", "=", journal.id),
                ("line_ids", "!=", False),
                ("date", "!=", False),
            ]
        )
        if not registers:
            continue
        before = {
            register.id: (register.balance_start, register.balance_end_real)
            for register in registers
        }
        following = {
            register.id: register._l10n_ro_follows_its_lines()
            or register.currency_id.is_zero(register.balance_end_real)
            for register in registers
        }
        statement_obj._l10n_ro_refresh_registers(
            {journal: (min(registers.mapped("date")), following)}
        )
        changed = registers.filtered(
            lambda register, before=before: (
                register.balance_start,
                register.balance_end_real,
            )
            != before[register.id]
        )
        if changed:
            _logger.info(
                "Cash register %s: balances carried over in %s register(s)",
                journal.code,
                len(changed),
            )
