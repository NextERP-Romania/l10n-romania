# Copyright (C) 2015-2020 Deltatech
# Copyright (C) 2022 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).


from odoo import api, fields, models


class AccountBankStatement(models.Model):
    _name = "account.bank.statement"
    _inherit = ["account.bank.statement", "l10n.ro.mixin"]

    @api.model
    def _l10n_ro_get_journal(self, vals):
        """Journal a statement is being created for.

        It is not always given: a statement made out of its lines takes the
        journal from them.
        """
        journal = self.env["account.journal"].browse(vals.get("journal_id"))
        if not journal and vals.get("line_ids"):
            journal = self.new(vals).journal_id
        return journal

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name") not in [None, "/", "", False]:
                continue
            # the company of a statement is the one of its journal, which is
            # not necessarily the company the user is working in
            journal = self._l10n_ro_get_journal(vals)
            if not journal.company_id._check_is_l10n_ro_record():
                continue
            if journal.l10n_ro_statement_sequence_id:
                vals["name"] = journal.l10n_ro_statement_sequence_id.next_by_id()
            else:
                # sper sa nu fie doua statementuri in aceeasi zi
                vals["name"] = fields.Date.to_string(fields.Date.today())
        return super().create(vals_list)

    def _compute_display_name(self):
        res = super()._compute_display_name()
        for record in self:
            if record.is_l10n_ro_record and record.name == "/":
                record.display_name = fields.Date.to_string(record.date)
        return res

    @api.model
    def _l10n_ro_get_statement(self, journal, date):
        """Cash register of a journal for a given day, created when missing."""
        statement = self.search(
            [("journal_id", "=", journal.id), ("date", "=", date)], limit=1
        )
        if not statement:
            statement = self.sudo().create({"journal_id": journal.id, "date": date})
        return statement

    # -- balances of the register ------------------------------------------

    def _l10n_ro_follows_its_lines(self):
        """The ending balance is the computed one, nobody declared another."""
        self.ensure_one()
        return not self.currency_id.compare_amounts(
            self.balance_end_real, self.balance_end
        )

    def _l10n_ro_never_declared(self):
        """The ending balance is one odoo worked out, nobody declared it.

        Odoo sets the ending balance of a statement once, when it is
        created: to 0 for a register opened empty, or to the balance after
        the line it was made with -- a refund or a bank deposit opening the
        register of the day from the till. The lines coming later leave it
        there. An ending balance that is the computed one, 0, or the balance
        after one of the first lines of the register is such a leftover; one
        that is none of those was typed by somebody, the money counted.
        """
        self.ensure_one()
        currency = self.currency_id
        if self._l10n_ro_follows_its_lines() or currency.is_zero(self.balance_end_real):
            return True
        balance = self.balance_start
        lines = self.line_ids.filtered(lambda line: line.state == "posted")
        for line in lines.sorted("internal_index"):
            balance += line.amount
            if not currency.compare_amounts(balance, self.balance_end_real):
                return True
        return False

    @api.model
    def _l10n_ro_repair_registers(self):
        """Carry the balances over in the cash registers kept so far.

        Return the registers whose balances changed.
        """
        changed = self.browse()
        journals = self.env["account.journal"].search(
            [("type", "=", "cash"), ("l10n_ro_auto_statement", "=", True)]
        )
        for journal in journals:
            if not journal.company_id._check_is_l10n_ro_record():
                continue
            registers = self.search(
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
                register.id: register._l10n_ro_never_declared()
                for register in registers
            }
            self._l10n_ro_refresh_registers(
                {journal: (min(registers.mapped("date")), following)}
            )
            changed |= registers.filtered(
                lambda register, before=before: (
                    register.balance_start,
                    register.balance_end_real,
                )
                != before[register.id]
            )
        return changed

    @api.model
    def _l10n_ro_register_snapshot(self, days):
        """Registers about to change, and which of them follow their lines.

        ``days`` are (statement or journal, date) pairs: the registers of
        the journal from that day on are the ones a change of the day
        reaches, as each hands its balance over to the next one.
        """
        starts = {}
        for record, date in days:
            journal = record.journal_id if record._name == self._name else record
            date = fields.Date.to_date(date)
            if not (
                date
                and journal.type == "cash"
                and journal.l10n_ro_auto_statement
                and journal.company_id._check_is_l10n_ro_record()
            ):
                continue
            starts[journal] = min(starts.get(journal, date), date)
        snapshot = {}
        for journal, start in starts.items():
            registers = self.search(
                [("journal_id", "=", journal.id), ("date", ">=", start)]
            )
            snapshot[journal] = (
                start,
                {
                    register.id: register._l10n_ro_follows_its_lines()
                    for register in registers
                },
            )
        return snapshot

    @api.model
    def _l10n_ro_refresh_registers(self, snapshot):
        """Carry the balances over from one register to the next.

        Odoo works the opening balance of a statement out of the ending
        balance of the one before only when the statement is created, and
        the ending balance at the same time: a register opened for its first
        payment ends with 0 and hands 0 over to the next day. Here each
        register takes its opening balance from the one before and, unless
        someone declared another one, ends with the balance of its lines.
        """
        for journal, (start, following) in snapshot.items():
            registers = self.search(
                [
                    ("journal_id", "=", journal.id),
                    ("date", ">=", start),
                    ("line_ids", "!=", False),
                ]
            ).sorted(lambda register: (register.first_line_index or "", register.id))
            for register in registers:
                declared = register.balance_end_real
                register._compute_balance_start()
                register.balance_end_real = (
                    register.balance_end
                    if following.get(register.id, True)
                    else declared
                )


class AccountBankStatementLine(models.Model):
    _name = "account.bank.statement.line"
    _inherit = ["account.bank.statement.line", "l10n.ro.mixin"]

    is_l10n_ro_payment_disposal = fields.Boolean()

    def _l10n_ro_move_to_statement_of_the_day(self):
        """Keep the line in the register of the day it is dated.

        A payment can be cancelled, dated another day and posted again. A
        register takes the date of its lines, so one holding a single line
        simply follows it; one holding lines of another day would end up
        spanning two days, and the line moves out of it.
        """
        for line in self:
            statement = line.statement_id
            if statement and all(
                other.date == line.date for other in statement.line_ids
            ):
                continue
            # leave first, so that the register takes its own date back
            line.statement_id = False
            line.statement_id = self.env[
                "account.bank.statement"
            ]._l10n_ro_get_statement(line.journal_id, line.date)

    def _l10n_ro_stands_for(self, payment):
        """The line still says what the payment says."""
        self.ensure_one()
        amount = (
            -payment.amount if payment.payment_type == "outbound" else payment.amount
        )
        return (
            self.date == payment.date
            and self.currency_id.compare_amounts(self.amount, amount) == 0
            and self.partner_id == payment.partner_id
        )

    def _l10n_ro_drop(self):
        """Take the line out of the register, with what it reconciled."""
        for line in self:
            line.move_id.line_ids.remove_move_reconcile()
            # a valid and complete register does not let its lines go,
            # see account.bank.statement.line._check_allow_unlink
            line.statement_id = False
            line.unlink()

    def _l10n_ro_get_payment(self):
        """Payment this cash register line stands for, if any."""
        self.ensure_one()
        return self.env["account.payment"].search(
            [("l10n_ro_statement_line_id", "=", self.id)], limit=1
        )

    def _l10n_ro_register_days(self):
        return [(line.statement_id or line.journal_id, line.date) for line in self] + [
            (line.statement_id, line.statement_id.date)
            for line in self
            if line.statement_id
        ]

    @api.model_create_multi
    def create(self, vals_list):
        statement_obj = self.env["account.bank.statement"]
        days = []
        for vals in vals_list:
            if not vals.get("statement_id"):
                # a line joining no register is put in one when it is posted,
                # and that goes through write
                continue
            # the journal and the date of an empty register are not known
            # yet: they are the ones of its lines
            statement = statement_obj.browse(vals["statement_id"])
            journal = self.env["account.journal"].browse(vals.get("journal_id"))
            days.append((journal or statement, vals.get("date") or statement.date))
        snapshot = statement_obj._l10n_ro_register_snapshot(days)
        lines = super().create(vals_list)
        if snapshot:
            statement_obj._l10n_ro_refresh_registers(snapshot)
        return lines

    def write(self, vals):
        if not ({"statement_id", "amount", "date"} & set(vals)):
            return super().write(vals)
        statement_obj = self.env["account.bank.statement"]
        statement = statement_obj.browse(vals.get("statement_id"))
        snapshot = statement_obj._l10n_ro_register_snapshot(
            self._l10n_ro_register_days()
            + [(statement, statement.date)]
            + [(line.journal_id, vals.get("date")) for line in self if vals.get("date")]
        )
        res = super().write(vals)
        if snapshot:
            statement_obj._l10n_ro_refresh_registers(snapshot)
        return res

    def unlink(self):
        statement_obj = self.env["account.bank.statement"]
        snapshot = statement_obj._l10n_ro_register_snapshot(
            self._l10n_ro_register_days()
        )
        res = super().unlink()
        if snapshot:
            statement_obj._l10n_ro_refresh_registers(snapshot)
        return res

    def _synchronize_to_moves(self, changed_fields):
        # A line standing for a payment is written by the payment itself. The
        # standard synchronization rebuilds the entry as liquidity + suspense
        # and drops every other line, which would remove the receivable/payable
        # line of the payment, or its outstanding line, undoing the
        # reconciliation with the invoice.
        lines = self.filtered(
            lambda line: not (
                line.is_l10n_ro_record
                and line.journal_id.type == "cash"
                and line._l10n_ro_get_payment()
            )
        )
        return super(AccountBankStatementLine, lines)._synchronize_to_moves(
            changed_fields
        )
