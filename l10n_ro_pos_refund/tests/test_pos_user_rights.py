# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
"""A shop manager closes his till with his own user.

He is a Point of Sale / User, an Inventory / User and a Purchase / User, with
no accounting rights: the daily sale report and the payment disposal of a
cash move are his to print, and no accounting record is opened to him.
"""

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import CommonPosTest

DISPOSAL = "l10n_ro_payment_receipt_report.action_report_bank_statement_line_payment"


@tagged("post_install", "-at_install")
class TestL10nRoPosUserRights(CommonPosTest):
    @classmethod
    @CommonPosTest.setup_country("ro")
    def setUpClass(cls):
        super().setUpClass()
        cls.config = cls.pos_config_usd
        cls.config.open_ui()
        cls.session = cls.config.current_session_id
        groups = (
            cls.env.ref("point_of_sale.group_pos_user")
            + cls.env.ref("stock.group_stock_user")
            # Not a dependency: there when the shop also buys from the till.
            + (
                cls.env.ref("purchase.group_purchase_user", raise_if_not_found=False)
                or cls.env["res.groups"]
            )
        )
        cls.pos_user = cls.env["res.users"].create(
            {
                "name": "Shop manager",
                "login": "ro_pos_shop_manager",
                "company_id": cls.env.company.id,
                "company_ids": [Command.set(cls.env.company.ids)],
                "group_ids": [Command.set(groups.ids)],
            }
        )
        cls.session.try_cash_in_out(
            "out", 10.0, "errand", False, {"translatedType": "out"}
        )
        cls.cash_line = cls.session.statement_line_ids[-1:]

    def _render(self, report, ids):
        return (
            self.env["ir.actions.report"]
            .with_user(self.pos_user)
            ._render_qweb_html(report, ids)[0]
            .decode()
        )

    def test_pos_user_closes_and_prints_the_daily_sale_report(self):
        self.assertTrue(
            self._render("point_of_sale.sale_details_report", self.session.ids)
        )
        session = self.session.with_user(self.pos_user)
        session.post_closing_cash_details(self.session.cash_register_balance_end)
        session.close_session_from_ui()
        self.assertEqual(self.session.state, "closed")
        self.assertTrue(
            self._render("point_of_sale.sale_details_report", self.session.ids)
        )

    def test_pos_user_prints_the_payment_disposal(self):
        self.assertTrue(self._render(DISPOSAL, self.cash_line.ids))

    def test_no_accounting_record_is_opened(self):
        """The fix reads in sudo for the report, it grants no access."""
        Line = self.env["account.bank.statement.line"].with_user(self.pos_user)
        with self.assertRaises(AccessError):
            Line.browse(self.cash_line.id).move_id.read(["name"])
        self.assertFalse(
            self.env["account.payment"].with_user(self.pos_user).has_access("read")
        )
        # A statement line that is not a till's stays out of reach.
        other = self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.company_data["default_journal_bank"].id,
                "amount": 5.0,
                "payment_ref": "bank",
            }
        )
        with self.assertRaises(AccessError):
            self._render(DISPOSAL, other.ids)
