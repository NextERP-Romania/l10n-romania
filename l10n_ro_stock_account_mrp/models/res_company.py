# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from datetime import timedelta

from odoo import Command, fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    l10n_ro_wip_mode = fields.Selection(
        [
            ("wizard", "At month end, with the WIP wizard"),
            ("always", "On every consumption and time of an open order"),
            ("cross_month", "Only for the orders running over several months"),
        ],
        string="Work in Progress (331)",
        default="wizard",
        required=True,
        help="When the work in progress is booked 331 = 711.\n"
        "At month end: the manufacturing WIP wizard, reversed the next day.\n"
        "On every consumption and time: each component taken out and each "
        "time recorded on an open order is booked at its own date.\n"
        "Only for the orders running over several months: as soon as an "
        "order has consumptions or times in two different months, what was "
        "recorded so far is booked at its own dates, and from then on every "
        "consumption and time of the order.\n"
        "The work in progress of an order is reversed when its finished "
        "product is received.",
    )

    def _l10n_ro_wip_accounts(self):
        self.ensure_one()
        chart = self.env["account.chart.template"].with_company(self)
        wip = self.account_production_wip_account_id or chart.ref(
            "pcg_331", raise_if_not_found=False
        )
        production = self.account_production_wip_overhead_account_id or chart.ref(
            "pcg_711", raise_if_not_found=False
        )
        return wip, production

    def _l10n_ro_post_entry(self, journal, date, ref, entry_type, lines, **extra):
        """Post an entry of this module.

        :param lines: list of (account, balance, product, warehouse)
        A date inside a locked period moves to the first open day.
        """
        self.ensure_one()
        lock = self._get_user_fiscal_lock_date(journal)
        if lock and date <= lock:
            date = lock + timedelta(days=1)
        move = (
            self.env["account.move"]
            .sudo()
            .create(
                {
                    "company_id": self.id,
                    "journal_id": journal.id,
                    "date": date,
                    "ref": ref,
                    "move_type": "entry",
                    "l10n_ro_price_difference_type": entry_type,
                    "line_ids": [
                        Command.create(
                            {
                                "name": ref,
                                "account_id": account.id,
                                "balance": balance,
                                "product_id": product.id,
                                "l10n_ro_warehouse_id": warehouse.id,
                            }
                        )
                        for account, balance, product, warehouse in lines
                    ],
                    **extra,
                }
            )
        )
        move._post()
        return move

    def _l10n_ro_cron_wip_cross_month(self):
        """Orders of the previous months without any activity in the current
        month still need their work in progress at month end."""
        companies = self.search(
            [
                ("l10n_ro_accounting", "=", True),
                ("l10n_ro_wip_mode", "=", "cross_month"),
            ]
        )
        productions = self.env["mrp.production"].search(
            [
                ("company_id", "in", companies.ids),
                ("state", "not in", ("draft", "done", "cancel")),
                ("l10n_ro_wip_active", "=", False),
            ]
        )
        today = fields.Date.context_today(self)
        for production in productions:
            production.with_company(production.company_id)._l10n_ro_wip_update(today)
