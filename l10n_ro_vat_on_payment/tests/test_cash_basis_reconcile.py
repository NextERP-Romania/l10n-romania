# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.l10n_ro_vat_on_payment.hooks import reconcile_cash_basis_transition


@tagged("post_install", "-at_install")
class TestCashBasisReconcile(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("ro")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.tax_exigibility = True
        cls.transition = cls.env["account.account"].create(
            {
                "name": "VAT not exigible",
                "code": "442899",
                "account_type": "liability_current",
                "reconcile": False,
            }
        )
        cls.vat = cls.env["account.account"].create(
            {
                "name": "VAT collected",
                "code": "442799",
                "account_type": "liability_current",
            }
        )
        repartition = [
            (0, 0, {"repartition_type": "base"}),
            (0, 0, {"repartition_type": "tax", "account_id": cls.vat.id}),
        ]
        # a chart load skips the "transition account must reconcile" rule
        cls.tax = (
            cls.env["account.tax"]
            .with_context(chart_template_load=True)
            .create(
                {
                    "name": "21% on payment (test)",
                    "amount": 21,
                    "type_tax_use": "sale",
                    "tax_exigibility": "on_payment",
                    "cash_basis_transition_account_id": cls.transition.id,
                    "invoice_repartition_line_ids": repartition,
                    "refund_repartition_line_ids": repartition,
                }
            )
        )

    def test_reconcile_transition_with_cash_basis_entry(self):
        invoice = self.init_invoice(
            "out_invoice", amounts=[100], taxes=self.tax, post=True
        )
        # the cash basis entry of a full payment: 21 back from the transition
        # account to the VAT account, linked to its invoice
        caba = self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": self.company_data["default_journal_misc"].id,
                "tax_cash_basis_origin_move_id": invoice.id,
                "line_ids": [
                    (0, 0, {"account_id": self.transition.id, "debit": 21.0}),
                    (0, 0, {"account_id": self.vat.id, "credit": 21.0}),
                ],
            }
        )
        caba.action_post()
        transition_lines = (invoice.line_ids | caba.line_ids).filtered(
            lambda line: line.account_id == self.transition
        )
        self.assertEqual(len(transition_lines), 2)
        self.assertFalse(any(transition_lines.mapped("reconciled")))

        reconcile_cash_basis_transition(self.env)

        self.assertTrue(self.transition.reconcile)
        self.assertTrue(all(transition_lines.mapped("reconciled")))
        # a second run finds nothing left to do
        reconcile_cash_basis_transition(self.env)
        self.assertTrue(all(transition_lines.mapped("reconciled")))
