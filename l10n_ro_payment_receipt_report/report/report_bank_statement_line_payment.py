# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, models


class ReportBankStatementLinePayment(models.AbstractModel):
    _name = (
        "report.l10n_ro_payment_receipt_report."
        "report_bank_statement_line_payment_template"
    )
    _description = "Payment disposal / collection"
    # The name Odoo derives from the report is longer than PostgreSQL allows.
    _table = "report_l10n_ro_bsl_payment"

    @api.model
    def _get_report_values(self, docids, data=None):
        """The statement lines to print, read in sudo for a till's cash moves.

        A cash in / out or a cash refund at the point of sale is a statement
        line of the session; the disposal printed right after it has to come
        out for the cashier, who may read the session but not the journal
        entry behind the line (whose rules the line inherits). Only lines of
        a session the user may read are read in sudo; any other line is read
        as the user, with the usual access check.
        """
        Line = self.env["account.bank.statement.line"]
        lines = Line.browse(docids).exists()
        if not self.env.su and "pos_session_id" in Line._fields:
            pos_lines = lines.sudo().filtered("pos_session_id")
            if pos_lines and self.env.user.has_group("point_of_sale.group_pos_user"):
                pos_lines.pos_session_id.with_env(self.env).check_access("read")
                (lines - pos_lines.with_env(self.env)).check_access("read")
                docs = lines.sudo()
            else:
                lines.check_access("read")
                docs = lines
        else:
            docs = lines
        return {
            "doc_ids": docs.ids,
            "doc_model": "account.bank.statement.line",
            "docs": docs,
        }
