# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
"""What a shop manager prints at the till with his own user.

He is a Point of Sale / User and an Inventory / User, with no accounting
rights: the daily sale report and the payment disposal of a cash move are
his to print all the same.
"""

from odoo import Command
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import CommonPosTest


@tagged("post_install", "-at_install")
class TestL10nRoPosUserRights(CommonPosTest):
    @classmethod
    @CommonPosTest.setup_country("ro")
    def setUpClass(cls):
        super().setUpClass()
        cls.config = cls.pos_config_usd
        cls.config.open_ui()
        cls.session = cls.config.current_session_id
        cls.pos_user = cls.env["res.users"].create(
            {
                "name": "Shop manager",
                "login": "ro_pos_shop_manager",
                "company_id": cls.env.company.id,
                "company_ids": [Command.set(cls.env.company.ids)],
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("point_of_sale.group_pos_user").id,
                            cls.env.ref("stock.group_stock_user").id,
                        ]
                    )
                ],
            }
        )

    def test_pos_user_prints_the_daily_sale_report(self):
        report = self.env["report.point_of_sale.report_saledetails"]
        details = report.with_user(self.pos_user).get_sale_details(
            session_ids=self.session.ids
        )
        self.assertIn("payments", details)

    def test_pos_user_reads_the_entry_of_a_cash_move(self):
        self.session.try_cash_in_out(
            "out", 10.0, "errand", False, {"translatedType": "out"}
        )
        line = self.session.statement_line_ids[-1:]
        self.assertTrue(line)
        line = line.with_user(self.pos_user)
        # The payment disposal is printed off this line, whose entry it reads.
        self.assertTrue(line.move_id.read(["name"]))
        self.assertEqual(line.read(["amount"])[0]["amount"], -10.0)

    def test_pos_user_does_not_read_other_payments(self):
        payment = self.env["account.payment"].create(
            {
                "payment_type": "outbound",
                "partner_type": "supplier",
                "partner_id": self.partner_a.id,
                "amount": 5.0,
                "journal_id": self.company_data["default_journal_bank"].id,
            }
        )
        Payment = self.env["account.payment"]
        self.assertFalse(
            Payment.with_user(self.pos_user).search([("id", "=", payment.id)])
        )
        # An accountant who also works a till keeps every payment.
        self.pos_user.group_ids += self.env.ref("account.group_account_invoice")
        self.assertEqual(
            Payment.with_user(self.pos_user).search([("id", "=", payment.id)]),
            payment,
        )
