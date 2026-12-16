# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import logging

_logger = logging.getLogger(__name__)


def reconcile_cash_basis_transition(env):
    """Make the transition accounts of the cash basis taxes reconcilable and
    match the not exigible VAT of each invoice with its cash basis entries.

    Odoo reconciles them itself only when the account allows it at payment
    time. Taxes created or migrated with a transition account (4428) that does
    not allow reconciliation leave every invoice open on it: the VAT already
    moved to 4426 / 4427 is not known and the account cannot be checked.
    """
    taxes = (
        env["account.tax"]
        .with_context(active_test=False)
        .search(
            [
                ("tax_exigibility", "=", "on_payment"),
                ("cash_basis_transition_account_id", "!=", False),
                ("company_id.chart_template", "=", "ro"),
            ]
        )
    )
    accounts = taxes.cash_basis_transition_account_id
    to_flag = accounts.filtered(lambda account: not account.reconcile)
    if to_flag:
        _logger.info(
            "Allow reconciliation on the cash basis transition accounts %s",
            to_flag.mapped("display_name"),
        )
        to_flag.write({"reconcile": True})
    if not accounts:
        return
    Line = env["account.move.line"]
    caba_lines = Line.search(
        [
            ("account_id", "in", accounts.ids),
            ("parent_state", "=", "posted"),
            ("reconciled", "=", False),
            ("move_id.tax_cash_basis_origin_move_id", "!=", False),
        ]
    )
    by_origin = {}
    for line in caba_lines:
        key = (line.move_id.tax_cash_basis_origin_move_id, line.account_id)
        by_origin.setdefault(key, Line)
        by_origin[key] |= line
    done = 0
    for (origin, account), lines in by_origin.items():
        invoice_lines = origin.line_ids.filtered(
            lambda line, account=account: (
                line.account_id == account and not line.reconciled
            )
        )
        if not invoice_lines or origin.state != "posted":
            continue
        (invoice_lines | lines).reconcile()
        done += 1
    _logger.info("Reconciled the cash basis transition lines of %s invoices", done)


def post_init_hook(env):
    reconcile_cash_basis_transition(env)
