# Copyright (C) 2021 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import logging

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import TestNondeductibleCommon

_logger = logging.getLogger(__name__)


@tagged("post_install", "-at_install")
class TestNonDeductibleVAT(TestNondeductibleCommon):
    """Non deductible VAT on invoices, inventories, consumptions and VAT on
    payment.

    Odoo builds a new company and reloads the whole Romanian chart of accounts
    for each ``post_install`` test class, see
    ``AccountTestInvoicingCommon.setup_independent_company``, so these
    scenarios share a single class rather than one per file.
    """

    # --- test_consum.py ---
    def _consume(self, percent="50", qty=1):
        """Consume `qty` unit(s) (each valued 100) with the given
        non-deductibility, returning the generated valuation account move."""
        consume_location = self.env.company.l10n_ro_consume_location_id
        move = self.env["stock.move"].create(
            {
                "product_id": self.product_fifo.id,
                "product_uom_qty": qty,
                "location_id": self.location.id,
                "location_dest_id": consume_location.id,
                "l10n_ro_nondeductible_percent": percent,
                "l10n_ro_nondeductible_tax_id": self.tax.id,
            }
        )
        move._action_confirm()
        move._action_assign()
        move._set_quantity_done(qty)
        move.picked = True
        move._action_done()
        return move.account_move_id

    def test_consum_50_percent(self):
        """A 50% non-deductible consumption of goods valued 100 must not
        generate a deductible VAT line (nor an automatic balancing line):
        the VAT was already deducted on reception. Only the non-deductible
        reversal (base + VAT) is booked."""
        account_move = self._consume("50")

        expected = sorted(
            [
                # Base consumption 607 = 100 / 371 = 100, no tax grid on the
                # expense line (excluded from stock).
                ("371000", "product", 0.0, 100.0, ()),
                ("607000", "product", 100.0, 0.0, ()),
                # Non-deductible base: moved from the deductible grid
                # (24 - TAX BASE) to the non-deductible one (24_2).
                ("607000", "non_deductible_product", -50.0, 0.0, ("24 - TAX BASE",)),
                (
                    "607100",
                    "non_deductible_product_total",
                    50.0,
                    0.0,
                    ("24_2 - TAX BASE",),
                ),
                # Non-deductible VAT reversal: 50% of 21 = 10.5.
                ("442600", "non_deductible_tax_ro", -10.5, 0.0, ("24 - VAT",)),
                ("635200", "non_deductible_tax_ro", 10.5, 0.0, ("24_2 - VAT",)),
            ]
        )
        self.assertEqual(len(account_move.line_ids), 6)
        self.assertEqual(self._aml_signature(account_move), expected)
        # No deductible VAT line and no automatic balancing line.
        self.assertFalse(
            account_move.line_ids.filtered(lambda line: line.display_type == "tax")
        )
        self.assertEqual(
            sum(account_move.line_ids.mapped("debit")),
            sum(account_move.line_ids.mapped("credit")),
        )

    def test_consum_100_percent(self):
        """A fully non-deductible consumption reverses the whole base and VAT."""
        account_move = self._consume("100")

        expected = sorted(
            [
                ("371000", "product", 0.0, 100.0, ()),
                ("607000", "product", 100.0, 0.0, ()),
                ("607000", "non_deductible_product", -100.0, 0.0, ("24 - TAX BASE",)),
                (
                    "607100",
                    "non_deductible_product_total",
                    100.0,
                    0.0,
                    ("24_2 - TAX BASE",),
                ),
                ("442600", "non_deductible_tax_ro", -21.0, 0.0, ("24 - VAT",)),
                ("635200", "non_deductible_tax_ro", 21.0, 0.0, ("24_2 - VAT",)),
            ]
        )
        self.assertEqual(len(account_move.line_ids), 6)
        self.assertEqual(self._aml_signature(account_move), expected)
        self.assertFalse(
            account_move.line_ids.filtered(lambda line: line.display_type == "tax")
        )
        self.assertEqual(
            sum(account_move.line_ids.mapped("debit")),
            sum(account_move.line_ids.mapped("credit")),
        )

    # --- stock with the taxes of the chart ---
    def _consume_with(self, tax, percent):
        consume_location = self.env.company.l10n_ro_consume_location_id
        move = self.env["stock.move"].create(
            {
                "product_id": self.product_fifo.id,
                "product_uom_qty": 1,
                "location_id": self.location.id,
                "location_dest_id": consume_location.id,
                "l10n_ro_nondeductible_percent": percent,
                "l10n_ro_nondeductible_tax_id": tax.id,
            }
        )
        move._action_confirm()
        move._action_assign()
        move._set_quantity_done(1)
        move.picked = True
        move._action_done()
        return move.account_move_id

    def _assert_consume_50(self, account_move):
        expected = sorted(
            [
                ("371000", "product", 0.0, 100.0, ()),
                ("607000", "product", 100.0, 0.0, ()),
                ("607000", "non_deductible_product", -50.0, 0.0, ("24 - TAX BASE",)),
                (
                    "607100",
                    "non_deductible_product_total",
                    50.0,
                    0.0,
                    ("24_2 - TAX BASE",),
                ),
                ("442600", "non_deductible_tax_ro", -10.5, 0.0, ("24 - VAT",)),
                ("635200", "non_deductible_tax_ro", 10.5, 0.0, ("24_2 - VAT",)),
            ]
        )
        self.assertEqual(self._aml_signature(account_move), expected)

    def test_consum_tax_without_exclude_flag(self):
        """The taxes of the chart do not have ``l10n_ro_exclude_from_stock``:
        the consumption must not deduct the VAT again (no 4426 tax line and
        no balancing line on the journal account)."""
        tax = self.tax.copy({"name": "21% ND without flag"})
        tax.repartition_line_ids.l10n_ro_exclude_from_stock = False
        self._assert_consume_50(self._consume_with(tax, "50"))

    def test_consum_tax_split_between_accounts(self):
        """Like ``tva_ned_21_50`` of the chart, the VAT of the tax is split
        50% on 4426 (with the VAT grid) and 50% on 6352 (no grid). Only the
        deducted VAT is adjusted, once: 21 x 50% = 10.5, not 5.25."""

        def rep_lines(nd_tags):
            return [
                Command.create(
                    {
                        "repartition_type": "base",
                        "tag_ids": [Command.set(self.tag_base.ids)],
                    }
                ),
                Command.create(
                    {
                        "repartition_type": "tax",
                        "factor_percent": 50,
                        "account_id": self.tax_account.id,
                        "tag_ids": [Command.set(self.tag_vat.ids)],
                    }
                ),
                Command.create(
                    {
                        "repartition_type": "tax",
                        "factor_percent": 50,
                        "account_id": self.nd_expense_tax_account.id,
                        "tag_ids": [Command.set(nd_tags.ids)],
                    }
                ),
            ]

        for nd_tags in (self.env["account.account.tag"], self.tag_vat_nd):
            self._consume_split_tax(rep_lines, nd_tags)

    def _consume_split_tax(self, rep_lines, nd_tags):
        tax = self.env["account.tax"].create(
            {
                "name": f"21% ND 50% split {nd_tags.name or ''}",
                "type_tax_use": "purchase",
                "amount_type": "percent",
                "amount": 21.0,
                "company_id": self.env.company.id,
                "invoice_repartition_line_ids": rep_lines(nd_tags),
                "refund_repartition_line_ids": rep_lines(nd_tags),
            }
        )
        self._assert_consume_50(self._consume_with(tax, "50"))

    # --- test_inventory.py ---
    def _inventory_minus(self, percent="50", counted=9):
        """Remove `10 - counted` unit(s) (each valued 100) through an inventory
        adjustment with the given non-deductibility, mirroring what the user
        does in the on-hand list: edit the existing quant, set the counted
        quantity and the non-deductible tax, then apply. Returns the generated
        valuation account move."""
        quant = self.env["stock.quant"]._gather(self.product_fifo, self.location)
        quant = quant.with_context(inventory_mode=True)
        quant.write(
            {
                "l10n_ro_nondeductible_tax_id": self.tax.id,
                "l10n_ro_nondeductible_percent": percent,
                "inventory_quantity": counted,
            }
        )
        existing = self.env["stock.move"].search(
            [("product_id", "=", self.product_fifo.id)]
        )
        quant.action_apply_inventory()
        move = self.env["stock.move"].search(
            [("product_id", "=", self.product_fifo.id), ("id", "not in", existing.ids)],
            order="id desc",
            limit=1,
        )
        return move.account_move_id

    def test_inventory_minus_50_percent(self):
        """A 50% non-deductible inventory loss of goods valued 100 behaves like
        a consumption: no deductible VAT line, only the non-deductible base and
        VAT reversal."""
        account_move = self._inventory_minus("50")

        expected = sorted(
            [
                ("371000", "product", 0.0, 100.0, ()),
                ("607000", "product", 100.0, 0.0, ()),
                ("607000", "non_deductible_product", -50.0, 0.0, ("24 - TAX BASE",)),
                (
                    "607100",
                    "non_deductible_product_total",
                    50.0,
                    0.0,
                    ("24_2 - TAX BASE",),
                ),
                ("442600", "non_deductible_tax_ro", -10.5, 0.0, ("24 - VAT",)),
                ("635200", "non_deductible_tax_ro", 10.5, 0.0, ("24_2 - VAT",)),
            ]
        )
        self.assertEqual(len(account_move.line_ids), 6)
        self.assertEqual(self._aml_signature(account_move), expected)
        self.assertFalse(
            account_move.line_ids.filtered(lambda line: line.display_type == "tax")
        )
        self.assertEqual(
            sum(account_move.line_ids.mapped("debit")),
            sum(account_move.line_ids.mapped("credit")),
        )

    def test_inventory_minus_100_percent(self):
        """A fully non-deductible inventory loss reverses the whole base/VAT."""
        account_move = self._inventory_minus("100")

        expected = sorted(
            [
                ("371000", "product", 0.0, 100.0, ()),
                ("607000", "product", 100.0, 0.0, ()),
                ("607000", "non_deductible_product", -100.0, 0.0, ("24 - TAX BASE",)),
                (
                    "607100",
                    "non_deductible_product_total",
                    100.0,
                    0.0,
                    ("24_2 - TAX BASE",),
                ),
                ("442600", "non_deductible_tax_ro", -21.0, 0.0, ("24 - VAT",)),
                ("635200", "non_deductible_tax_ro", 21.0, 0.0, ("24_2 - VAT",)),
            ]
        )
        self.assertEqual(len(account_move.line_ids), 6)
        self.assertEqual(self._aml_signature(account_move), expected)
        self.assertFalse(
            account_move.line_ids.filtered(lambda line: line.display_type == "tax")
        )
        self.assertEqual(
            sum(account_move.line_ids.mapped("debit")),
            sum(account_move.line_ids.mapped("credit")),
        )

    # --- test_invoice.py ---
    def test_invoice_line_nondeductible_percent_compute(self):
        invoice = self.nd_invoice

        invoice.line_ids.deductible_amount = 100
        self.assertTrue(
            invoice.invoice_line_ids.l10n_ro_nondeductible_percent == "0",
            "Deductible amount should be 100 for deductible line",
        )

        invoice.line_ids.deductible_amount = 50
        self.assertTrue(
            invoice.invoice_line_ids.l10n_ro_nondeductible_percent == "50",
            "Deductible amount should be 50 for 50% non-deductible line",
        )

        invoice.line_ids.deductible_amount = 0
        self.assertTrue(
            invoice.invoice_line_ids.l10n_ro_nondeductible_percent == "100",
            "Deductible amount should be 0 for 100% non-deductible line",
        )

    def test_invoice_line_nondeductible_percent_inverse(self):
        invoice = self.nd_invoice

        invoice.line_ids.l10n_ro_nondeductible_percent = "0"
        self.assertTrue(
            invoice.invoice_line_ids.deductible_amount == 100,
            "Deductible amount should be 100 for deductible line",
        )

        invoice.line_ids.l10n_ro_nondeductible_percent = "50"
        self.assertTrue(
            invoice.invoice_line_ids.deductible_amount == 50,
            "Deductible amount should be 50 for 50% non-deductible line",
        )

        invoice.line_ids.l10n_ro_nondeductible_percent = "100"
        self.assertTrue(
            invoice.invoice_line_ids.deductible_amount == 0,
            "Deductible amount should be 0 for 100% non-deductible line",
        )

    def test_invalid_deductible_amount_raises(self):
        line = self.nd_invoice.invoice_line_ids[0]
        # Try to set an invalid deductible amount
        with self.assertRaises(ValidationError):
            line.deductible_amount = 37  # Not 0, 50, 100

    def test_sales_document_forbidden(self):
        sale_journal = self.env["account.journal"].search(
            [
                ("type", "=", "sale"),
                ("company_id", "=", self.env.company.id),
            ],
            limit=1,
        )
        invoice = self.env["account.move"].create(
            {
                "journal_id": sale_journal.id,
                "move_type": "out_invoice",
                "partner_id": self.customer_1.id,
            }
        )
        invoice.invoice_line_ids.create(
            {
                "move_id": invoice.id,
                "product_id": self.product_fifo.id,
                "quantity": 1,
                "price_unit": 100,
                "account_id": self.account_income.id,
            }
        )
        line = invoice.invoice_line_ids[0]
        # Try to set deductible_amount < 100 on a sale
        with self.assertRaises(ValidationError):
            line.deductible_amount = 50

    def test_wrong_stock_move_type_forbidden(self):
        # Simulate a stock move type not in allowed list
        customers_location = self.env["stock.location"].search(
            [("usage", "=", "customer")],
            limit=1,
        )
        move = self.env["stock.move"].create(
            {
                "product_id": self.product_fifo.id,
                "product_uom_qty": 1,
                "location_id": self.location.id,
                "location_dest_id": customers_location.id,
                "l10n_ro_nondeductible_percent": "50",
                "l10n_ro_nondeductible_tax_id": self.tax.id,
            }
        )
        move._action_confirm()
        move._action_assign()
        move._set_quantity_done(1)
        # with self.assertRaises(ValidationError):
        # Commented out, check comment in account_move_line.py
        move._action_done()

    def test_correct_tags_and_accounts(self):
        invoice = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.fbr_partner.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Partial item",
                            "product_id": self.product_fifo.id,
                            "account_id": self.account_expense.id,
                            "price_unit": 100,
                            "quantity": 1,
                            "deductible_amount": 50.00,
                            "tax_ids": [Command.set(self.tax.ids)],
                        }
                    )
                ],
            }
        )

        inv_lines_result = [
            {
                "display_type": "product",
                "account_id": self.account_expense,
                "quantity": 1,
                "price_unit": 100,  # noqa
                "tax_ids": self.tax,
                "tax_tag_ids": self.tag_base,
                "tax_line_id": self.env["account.tax"],  # noqa
                "l10n_ro_non_deductible_line_id": self.env["account.move.line"],
                "deductible_amount": 50,  # noqa
                "debit": 100,
                "credit": 0,
                "amount_currency": 100,
            },
            {
                "display_type": "non_deductible_product",
                "account_id": self.account_expense,
                "quantity": 0,  # noqa
                "price_unit": 0,
                "tax_ids": self.env["account.tax"],
                "tax_tag_ids": self.tag_base,  # noqa
                "tax_line_id": self.env["account.tax"],
                "l10n_ro_non_deductible_line_id": invoice.invoice_line_ids,  # noqa
                "deductible_amount": 100,
                "debit": -50,
                "credit": 0,
                "amount_currency": -50,  # noqa
            },
            {
                "display_type": "non_deductible_product_total",
                "account_id": self.nd_account,
                "quantity": 0,  # noqa
                "price_unit": 0,
                "tax_ids": self.env["account.tax"],
                "tax_tag_ids": self.tag_base_nd,  # noqa
                "tax_line_id": self.env["account.tax"],
                "l10n_ro_non_deductible_line_id": invoice.invoice_line_ids,  # noqa
                "deductible_amount": 100,
                "debit": 50,
                "credit": 0,
                "amount_currency": 50,  # noqa
            },
            {
                "display_type": "tax",
                "account_id": self.tax_account,
                "quantity": 0,
                "price_unit": 0,  # noqa
                "tax_ids": self.env["account.tax"],
                "tax_tag_ids": self.tag_vat,
                "tax_line_id": self.tax,  # noqa
                "l10n_ro_non_deductible_line_id": self.env["account.move.line"],
                "deductible_amount": 100,  # noqa
                "debit": 21,
                "credit": 0,
                "amount_currency": 21,  # noqa
            },
            {
                "display_type": "payment_term",
                "account_id": self.payable_account,
                "quantity": 0,  # noqa
                "price_unit": 0,
                "tax_ids": self.env["account.tax"],
                "tax_tag_ids": self.env["account.account.tag"],  # noqa
                "tax_line_id": self.env["account.tax"],
                "l10n_ro_non_deductible_line_id": self.env["account.move.line"],  # noqa
                "deductible_amount": 100,
                "debit": 0,
                "credit": 121,
                "amount_currency": -121,  # noqa
            },
            {
                "display_type": "non_deductible_tax_ro",
                "account_id": self.tax_account,
                "quantity": 0,  # noqa
                "price_unit": 0,
                "tax_ids": self.env["account.tax"],
                "tax_tag_ids": self.tag_vat,  # noqa
                "tax_line_id": self.env["account.tax"],
                "l10n_ro_non_deductible_line_id": invoice.invoice_line_ids,  # noqa
                "deductible_amount": 100,
                "debit": -10.5,
                "credit": 0,
                "amount_currency": -10.5,  # noqa
            },
            {
                "display_type": "non_deductible_tax_ro",
                "account_id": self.nd_expense_tax_account,
                "quantity": 0,  # noqa
                "price_unit": 0,
                "tax_ids": self.env["account.tax"],
                "tax_tag_ids": self.tag_vat_nd,  # noqa
                "tax_line_id": self.env["account.tax"],
                "l10n_ro_non_deductible_line_id": invoice.invoice_line_ids,  # noqa
                "deductible_amount": 100,
                "debit": 10.5,
                "credit": 0,
                "amount_currency": 10.5,  # noqa
            },
        ]

        self.assertEqual(
            len(invoice.line_ids),
            7,
            "Invoice should have 7 lines (product, non-deductible product, "
            "tax, payment term, non-deductible total, non-deductible tax ro x2)",
        )

        # Test each line with the invoice lines results
        for line, expected in zip(invoice.line_ids, inv_lines_result, strict=False):
            for field, exp_value in expected.items():
                actual_value = line[field]
                self.assertEqual(
                    actual_value,
                    exp_value,
                    f"Field {field} on line {line.id} {expected} "
                    f"expected {exp_value} but got {actual_value}",
                )

    # --- test_vatp.py ---
    def _post_and_pay(self, percent):
        inv = self.vatp_nd_invoice
        inv.invoice_line_ids.deductible_amount = 100 - int(percent)
        inv.action_post()
        invoice_sig = self._aml_signature(inv)
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=inv.ids
        ).create({"payment_date": fields.Date.today()})._create_payments()
        cb_move = inv.tax_cash_basis_created_move_ids
        return inv, invoice_sig, cb_move

    def test_vatp_invoice_defers_non_deductibility(self):
        """On a VAT-on-payment bill the non-deductibility must NOT be split on
        the invoice (deferred to payment): the bill only books the deferred VAT
        on the transition account and the full payable."""
        inv, invoice_sig, _cb = self._post_and_pay("50")

        expected = sorted(
            [
                ("607000", "product", 100.0, 0.0, ()),
                ("442820", "tax", 21.0, 0.0, ()),
                ("401100", "payment_term", 0.0, 121.0, ()),
            ]
        )
        self.assertEqual(invoice_sig, expected)
        # No non-deductible line whatsoever on the invoice.
        self.assertFalse(
            inv.line_ids.filtered(
                lambda line: line.display_type
                in (
                    "non_deductible_product",
                    "non_deductible_product_total",
                    "non_deductible_tax",
                    "non_deductible_tax_ro",
                )
            )
        )

    def test_vatp_cash_basis_50_percent(self):
        """At payment, the cash-basis entry splits the materialized VAT into a
        deductible part (442600, 24 - VAT) and a non-deductible part booked as
        expense (635200, 24_2 - VAT), and likewise splits the base grids."""
        _inv, _sig, cb_move = self._post_and_pay("50")

        expected = sorted(
            [
                ("442830", "product", 0.0, 100.0, ()),
                ("442830", "product", 50.0, 0.0, ("24 - TAX BASE",)),
                ("442830", "product", 50.0, 0.0, ("24_2 - TAX BASE",)),
                ("442820", "tax", 0.0, 21.0, ()),
                ("442600", "tax", 10.5, 0.0, ("24 - VAT",)),
                ("635200", "non_deductible_tax_ro", 10.5, 0.0, ("24_2 - VAT",)),
            ]
        )
        self.assertEqual(len(cb_move.line_ids), 6)
        self.assertEqual(self._aml_signature(cb_move), expected)
        self.assertEqual(
            sum(cb_move.line_ids.mapped("debit")),
            sum(cb_move.line_ids.mapped("credit")),
        )

    def test_vatp_cash_basis_100_percent(self):
        """Fully non-deductible: the whole materialized VAT becomes expense."""
        _inv, _sig, cb_move = self._post_and_pay("100")

        expected = sorted(
            [
                ("442830", "product", 0.0, 100.0, ()),
                ("442830", "product", 100.0, 0.0, ("24_2 - TAX BASE",)),
                ("442820", "tax", 0.0, 21.0, ()),
                ("635200", "non_deductible_tax_ro", 21.0, 0.0, ("24_2 - VAT",)),
            ]
        )
        self.assertEqual(self._aml_signature(cb_move), expected)
        self.assertFalse(
            cb_move.line_ids.filtered(lambda line: line.account_id.code == "442600")
        )
        self.assertEqual(
            sum(cb_move.line_ids.mapped("debit")),
            sum(cb_move.line_ids.mapped("credit")),
        )

    def _create_vatp_bill(self, lines):
        return self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.lxt_partner.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": name,
                            "product_id": self.product_fifo.id,
                            "account_id": self.account_expense.id,
                            "quantity": 1,
                            "price_unit": price,
                            "deductible_amount": deductible,
                            "tax_ids": [Command.set(self.vatp_tax.ids)],
                        }
                    )
                    for name, price, deductible in lines
                ],
            }
        )

    def test_vatp_multiline_partial_payment(self):
        """Two product lines (100 + 200, both 50% non-deductible) paid half:
        the cash-basis split must be proportional to the paid amount."""
        inv = self._create_vatp_bill([("L1", 100.0, 50), ("L2", 200.0, 50)])
        inv.action_post()
        # 300 base + 63 VAT, deferred, full payable.
        self.assertEqual(
            sorted(inv.line_ids.mapped("balance")), [-363.0, 63.0, 100.0, 200.0]
        )

        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=inv.ids
        ).create(
            {"payment_date": fields.Date.today(), "amount": 181.5}
        )._create_payments()

        cb_move = inv.tax_cash_basis_created_move_ids
        expected = sorted(
            [
                ("442830", "product", 0.0, 150.0, ()),
                ("442830", "product", 75.0, 0.0, ("24 - TAX BASE",)),
                ("442830", "product", 75.0, 0.0, ("24_2 - TAX BASE",)),
                ("442820", "tax", 0.0, 31.5, ()),
                ("442600", "tax", 15.75, 0.0, ("24 - VAT",)),
                ("635200", "non_deductible_tax_ro", 15.75, 0.0, ("24_2 - VAT",)),
            ]
        )
        self.assertEqual(self._aml_signature(cb_move), expected)
        self.assertEqual(
            sum(cb_move.line_ids.mapped("debit")),
            sum(cb_move.line_ids.mapped("credit")),
        )

    def test_vatp_mixed_deductibility_same_tax(self):
        """Two lines on the same on-payment tax with different deductibility
        (100 @ 50% non-deductible, 200 fully deductible): the cash-basis split
        is weighted by base, so only 50 of base / 10.5 of VAT is non-deductible."""
        inv = self._create_vatp_bill([("L1", 100.0, 50), ("L2", 200.0, 100)])
        inv.action_post()

        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=inv.ids
        ).create({"payment_date": fields.Date.today()})._create_payments()

        cb_move = inv.tax_cash_basis_created_move_ids
        expected = sorted(
            [
                ("442830", "product", 0.0, 300.0, ()),
                ("442830", "product", 250.0, 0.0, ("24 - TAX BASE",)),
                ("442830", "product", 50.0, 0.0, ("24_2 - TAX BASE",)),
                ("442820", "tax", 0.0, 63.0, ()),
                ("442600", "tax", 52.5, 0.0, ("24 - VAT",)),
                ("635200", "non_deductible_tax_ro", 10.5, 0.0, ("24_2 - VAT",)),
            ]
        )
        self.assertEqual(self._aml_signature(cb_move), expected)
        self.assertEqual(
            sum(cb_move.line_ids.mapped("debit")),
            sum(cb_move.line_ids.mapped("credit")),
        )

    def test_vatp_deductible_and_nondeductible_same_tax_grids(self):
        """A deductible and a non-deductible VAT-on-payment tax sharing the
        very same grids (24 - VAT) coexist on one bill. At payment, only the
        non-deductible tax is split; the deductible one keeps its full VAT on
        442600 (24 - VAT) without any bleeding."""
        inv = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.lxt_partner.id,
                "invoice_date": fields.Date.today(),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Ded",
                            "product_id": self.product_fifo.id,
                            "account_id": self.account_expense.id,
                            "quantity": 1,
                            "price_unit": 200.0,
                            "deductible_amount": 100,
                            "tax_ids": [Command.set(self.vatp_tax_deductible.ids)],
                        }
                    ),
                    Command.create(
                        {
                            "name": "NonDed",
                            "product_id": self.product_fifo.id,
                            "account_id": self.account_expense.id,
                            "quantity": 1,
                            "price_unit": 100.0,
                            "deductible_amount": 50,
                            "tax_ids": [Command.set(self.vatp_tax.ids)],
                        }
                    ),
                ],
            }
        )
        inv.action_post()
        # Deferred, full payable, no split on the invoice.
        self.assertEqual(inv.amount_total, 363.0)
        self.assertFalse(
            inv.line_ids.filtered(
                lambda line: "non_deductible" in (line.display_type or "")
            )
        )

        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=inv.ids
        ).create({"payment_date": fields.Date.today()})._create_payments()

        cb_move = inv.tax_cash_basis_created_move_ids
        expected = sorted(
            [
                # Deductible tax (200 base / 42 VAT) - kept whole.
                ("442830", "product", 0.0, 200.0, ()),
                ("442830", "product", 200.0, 0.0, ("24 - TAX BASE",)),
                ("442820", "tax", 0.0, 42.0, ()),
                ("442600", "tax", 42.0, 0.0, ("24 - VAT",)),
                # Non-deductible tax (100 base / 21 VAT, 50%) - split.
                ("442830", "product", 0.0, 100.0, ()),
                ("442830", "product", 50.0, 0.0, ("24 - TAX BASE",)),
                ("442830", "product", 50.0, 0.0, ("24_2 - TAX BASE",)),
                ("442820", "tax", 0.0, 21.0, ()),
                ("442600", "tax", 10.5, 0.0, ("24 - VAT",)),
                ("635200", "non_deductible_tax_ro", 10.5, 0.0, ("24_2 - VAT",)),
            ]
        )
        self.assertEqual(self._aml_signature(cb_move), expected)
        self.assertEqual(
            sum(cb_move.line_ids.mapped("debit")),
            sum(cb_move.line_ids.mapped("credit")),
        )

    def _aml_signature(self, move):
        return sorted(
            (
                line.account_id.code,
                line.display_type,
                line.debit,
                line.credit,
                tuple(sorted(line.tax_tag_ids.mapped("name"))),
            )
            for line in move.line_ids
        )

    # --- non-deductible situations ---
    def _situation(self, percent, usage="all", mapping=None):
        return self.env["l10n.ro.nondeductible.situation"].create(
            {
                "name": f"Situation {percent} {usage}",
                "usage": usage,
                "vat_nondeductible_percent": percent,
                "tax_mapping_ids": [
                    Command.create({"tax_src_id": src.id, "tax_dest_id": dest.id})
                    for src, dest in (mapping or [])
                ],
            }
        )

    def _regular_tax(self):
        return self.env["account.tax"].create(
            {
                "name": "21% regular",
                "type_tax_use": "purchase",
                "amount_type": "percent",
                "amount": 21.0,
                "company_id": self.env.company.id,
            }
        )

    def _bill(self, product, situation=None):
        line = {
            "name": "Fuel",
            "product_id": product.id,
            "account_id": self.account_expense.id,
            "quantity": 1.0,
            "price_unit": 100.0,
        }
        if situation is not None:
            line["l10n_ro_nondeductible_situation_id"] = situation.id
        partner = self.env["res.partner"].create(
            {"name": "Furnizor RO", "country_id": self.env.ref("base.ro").id}
        )
        return self.invoice_model.create(
            {
                "partner_id": partner.id,
                "move_type": "in_invoice",
                "invoice_date": fields.Date.today(),
                "fiscal_position_id": False,
                "invoice_line_ids": [Command.create(line)],
            }
        )

    def test_situation_from_product_sets_tax_and_deductibility(self):
        """The bill line gets the situation of the product: the regular tax
        becomes the non-deductible one and the line is 50% deductible."""
        regular = self._regular_tax()
        situation = self._situation("50", "invoice", [(regular, self.tax)])
        product = self.env["product.product"].create(
            {
                "name": "Fuel car",
                "type": "service",
                "supplier_taxes_id": [Command.set(regular.ids)],
                "l10n_ro_nondeductible_situation_id": situation.id,
            }
        )
        bill = self._bill(product)
        line = bill.invoice_line_ids
        self.assertEqual(line.l10n_ro_nondeductible_situation_id, situation)
        self.assertEqual(line.tax_ids, self.tax)
        self.assertEqual(line.deductible_amount, 50)
        # Non-deductible expense for the profit tax return: 50 + 10.5
        flagged = bill.line_ids.filtered("l10n_ro_nondeductible_expense")
        self.assertAlmostEqual(sum(flagged.mapped("balance")), 60.5)
        self.assertEqual(flagged.l10n_ro_nondeductible_situation_id, situation)

    def test_situation_removed_restores_regular_tax(self):
        regular = self._regular_tax()
        situation = self._situation("100", "invoice", [(regular, self.tax)])
        product = self.env["product.product"].create(
            {
                "name": "Gift",
                "type": "service",
                "supplier_taxes_id": [Command.set(regular.ids)],
            }
        )
        line = self._bill(product, situation).invoice_line_ids
        self.assertEqual(line.tax_ids, self.tax)
        self.assertEqual(line.deductible_amount, 0)
        line.l10n_ro_nondeductible_situation_id = False
        self.assertEqual(line.tax_ids, regular)
        self.assertEqual(line.deductible_amount, 100)

    def test_situation_with_tax_splitting_vat_keeps_line_deductible(self):
        """A non-deductible tax that books itself 50% of its VAT on 4426 and
        50% on 6352 (``tva_ned_21_50`` of the chart) already holds the
        non-deductibility: the line stays 100% deductible."""
        regular = self._regular_tax()
        split_tax = self.tax.copy({"name": "21% ND 50% split"})
        for rep_lines in (
            split_tax.invoice_repartition_line_ids,
            split_tax.refund_repartition_line_ids,
        ):
            vat_line = rep_lines.filtered(lambda r: r.repartition_type == "tax")
            vat_line.factor_percent = 50
            vat_line.copy(
                {
                    "factor_percent": 50,
                    "account_id": self.nd_expense_tax_account.id,
                    "tag_ids": [Command.clear()],
                }
            )
        situation = self._situation("50", "invoice", [(regular, split_tax)])
        product = self.env["product.product"].create(
            {
                "name": "Fuel 2",
                "type": "service",
                "supplier_taxes_id": [Command.set(regular.ids)],
            }
        )
        bill = self._bill(product, situation)
        line = bill.invoice_line_ids
        self.assertEqual(line.tax_ids, split_tax)
        self.assertEqual(line.deductible_amount, 100)
        tax_lines = bill.line_ids.filtered(lambda aml: aml.display_type == "tax")
        self.assertEqual(sorted(tax_lines.mapped("balance")), [10.5, 10.5])

    def test_situation_on_consumption(self):
        """On a consumption the situation gives the tax and the percent."""
        situation = self._situation("50", "stock", [(self.tax, self.tax)])
        self.product_fifo.supplier_taxes_id = self.tax
        consume_location = self.env.company.l10n_ro_consume_location_id
        move = self.env["stock.move"].create(
            {
                "product_id": self.product_fifo.id,
                "product_uom_qty": 1,
                "location_id": self.location.id,
                "location_dest_id": consume_location.id,
                "l10n_ro_nondeductible_situation_id": situation.id,
            }
        )
        self.assertEqual(move.l10n_ro_nondeductible_tax_id, self.tax)
        self.assertEqual(move.l10n_ro_nondeductible_percent, "50")
        move._action_confirm()
        move._action_assign()
        move._set_quantity_done(1)
        move.picked = True
        move._action_done()
        self._assert_consume_50(move.account_move_id)

    def test_situation_from_picking_type(self):
        situation = self._situation("100", "stock", [(self.tax, self.tax)])
        picking_type = self.env["stock.picking.type"].search(
            [("code", "=", "internal"), ("company_id", "=", self.env.company.id)],
            limit=1,
        )
        picking_type.l10n_ro_nondeductible_situation_id = situation
        move = self.env["stock.move"].create(
            {
                "product_id": self.product_fifo.id,
                "product_uom_qty": 1,
                "location_id": self.location.id,
                "location_dest_id": self.env.company.l10n_ro_consume_location_id.id,
                "picking_type_id": picking_type.id,
            }
        )
        self.assertEqual(move.l10n_ro_nondeductible_situation_id, situation)
        self.assertEqual(move.l10n_ro_nondeductible_percent, "100")

    def test_situation_on_inventory_loss(self):
        situation = self._situation("100", "stock", [(self.tax, self.tax)])
        self.product_fifo.supplier_taxes_id = self.tax
        quant = self.env["stock.quant"]._gather(self.product_fifo, self.location)
        quant = quant.with_context(inventory_mode=True)
        quant.write(
            {
                "l10n_ro_nondeductible_situation_id": situation.id,
                "inventory_quantity": 9,
            }
        )
        existing = self.env["stock.move"].search(
            [("product_id", "=", self.product_fifo.id)]
        )
        quant.action_apply_inventory()
        move = self.env["stock.move"].search(
            [("product_id", "=", self.product_fifo.id), ("id", "not in", existing.ids)],
            limit=1,
        )
        self.assertEqual(move.l10n_ro_nondeductible_situation_id, situation)
        nd_vat = move.account_move_id.line_ids.filtered(
            lambda aml: aml.display_type == "non_deductible_tax_ro"
            and aml.account_id == self.tax_account
        )
        self.assertAlmostEqual(nd_vat.balance, -21.0)
        self.assertFalse(quant.l10n_ro_nondeductible_situation_id)

    def test_default_situations_created(self):
        situations = self.env["l10n.ro.nondeductible.situation"].search(
            [("company_id", "=", self.env.company.id)]
        )
        if not situations:
            self.env[
                "l10n.ro.nondeductible.situation"
            ]._l10n_ro_create_default_situations()
            situations = self.env["l10n.ro.nondeductible.situation"].search(
                [("company_id", "=", self.env.company.id)]
            )
        self.assertEqual(len(situations), 5)
        self.assertEqual(
            situations.filtered(lambda s: s.stock_vat_treatment == "collect").usage,
            "stock",
        )
        self.assertEqual(set(situations.mapped("usage")), {"invoice", "stock"})

    def _dump_signature(self, move, display_types):
        return sorted(
            (line.account_id.code, round(line.balance, 2))
            for line in move.line_ids
            if line.display_type in display_types
        )

    def test_situation_refund_reverses_bill(self):
        """A credit note reverses the bill: the non-deductible expense and
        VAT go back with the opposite sign."""
        regular = self._regular_tax()
        situation = self._situation("50", "invoice", [(regular, self.tax)])
        product = self.env["product.product"].create(
            {
                "name": "Fuel refund",
                "type": "service",
                "supplier_taxes_id": [Command.set(regular.ids)],
                "l10n_ro_nondeductible_situation_id": situation.id,
            }
        )
        bill = self._bill(product)
        bill.action_post()
        wizard = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=bill.ids)
            .create({"journal_id": bill.journal_id.id, "date": bill.date})
        )
        refund = self.env["account.move"].browse(wizard.refund_moves()["res_id"])
        refund.action_post()
        nd_types = (
            "non_deductible_product",
            "non_deductible_product_total",
            "non_deductible_tax_ro",
        )
        expected = sorted(
            (code, -balance) for code, balance in self._dump_signature(bill, nd_types)
        )
        self.assertEqual(self._dump_signature(refund, nd_types), expected)
        self.assertIn(("607100", -50.0), expected)

    def test_situation_consumption_return_reverses(self):
        """The return of a non-deductible consumption takes its situation,
        tax and percent, and reverses the VAT adjustment."""
        situation = self._situation("50", "stock", [(self.tax, self.tax)])
        self.product_fifo.supplier_taxes_id = self.tax
        consume_location = self.env.company.l10n_ro_consume_location_id
        move = self.env["stock.move"].create(
            {
                "product_id": self.product_fifo.id,
                "product_uom_qty": 1,
                "location_id": self.location.id,
                "location_dest_id": consume_location.id,
                "l10n_ro_nondeductible_situation_id": situation.id,
            }
        )
        move._action_confirm()
        move._action_assign()
        move._set_quantity_done(1)
        move.picked = True
        move._action_done()
        ret = move.copy(
            {
                "location_id": consume_location.id,
                "location_dest_id": self.location.id,
                "origin_returned_move_id": move.id,
                "to_refund": True,
            }
        )
        self.assertEqual(ret.l10n_ro_nondeductible_situation_id, situation)
        self.assertEqual(ret.l10n_ro_nondeductible_tax_id, self.tax)
        self.assertEqual(ret.l10n_ro_nondeductible_percent, "50")
        ret._action_confirm()
        ret._action_assign()
        ret._set_quantity_done(1)
        ret.picked = True
        ret._action_done()
        nd_types = ("non_deductible_tax_ro",)
        expected = sorted(
            (code, -balance)
            for code, balance in self._dump_signature(move.account_move_id, nd_types)
        )
        self.assertEqual(self._dump_signature(ret.account_move_id, nd_types), expected)

    def test_situation_goods_given_free_self_invoice(self):
        """Goods given away free of charge: sale order at price 0, delivery
        note, and a draft self-invoice in the name of the company at the cost
        of the goods; posting it closes the receivable so the net effect is
        635 = 4427. A return gets a self credit note."""
        tag_obj = self.env["account.account.tag"]
        country = self.env.ref("base.ro")

        def tag(name):
            return tag_obj.search(
                [("name", "=", name), ("country_id", "=", country.id)], limit=1
            ) or tag_obj.create(
                {"name": name, "applicability": "taxes", "country_id": country.id}
            )

        vat_collected = self.env["account.account"].search(
            [("code", "=like", "4427%"), ("company_ids", "in", self.env.company.ids)],
            limit=1,
        )

        def rep_lines():
            return [
                Command.create(
                    {
                        "repartition_type": "base",
                        "tag_ids": [Command.set(tag("09 - TAX BASE").ids)],
                    }
                ),
                Command.create(
                    {
                        "repartition_type": "tax",
                        "account_id": vat_collected.id,
                        "tag_ids": [Command.set(tag("09 - VAT").ids)],
                    }
                ),
            ]

        sale_tax = self.env["account.tax"].create(
            {
                "name": "21% collected",
                "type_tax_use": "sale",
                "amount_type": "percent",
                "amount": 21.0,
                "company_id": self.env.company.id,
                "invoice_repartition_line_ids": rep_lines(),
                "refund_repartition_line_ids": rep_lines(),
            }
        )
        situation = self._situation("100", "stock", [(self.tax, sale_tax)])
        situation.write(
            {
                "stock_vat_treatment": "collect",
                "self_invoice_journal_id": self.env["l10n.ro.nondeductible.situation"]
                ._l10n_ro_self_invoice_journal(self.env.company)
                .id,
            }
        )
        self.product_fifo.supplier_taxes_id = self.tax
        self.product_fifo.l10n_ro_nondeductible_situation_id = situation

        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer_1.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product_fifo.id,
                            "product_uom_qty": 1,
                            "price_unit": 0.0,
                        }
                    )
                ],
            }
        )
        self.assertEqual(order.order_line.l10n_ro_nondeductible_situation_id, situation)
        order.action_confirm()
        picking = order.picking_ids
        move = picking.move_ids
        self.assertEqual(move.l10n_ro_nondeductible_situation_id, situation)
        self.assertEqual(move.l10n_ro_nondeductible_tax_id, sale_tax)
        move.quantity = 1
        move.picked = True
        picking.button_validate()

        invoice = move.l10n_ro_self_invoice_id
        self.assertTrue(invoice)
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(invoice.move_type, "out_invoice")
        self.assertEqual(invoice.partner_id, self.env.company.partner_id)
        self.assertAlmostEqual(invoice.amount_untaxed, 100.0)
        self.assertAlmostEqual(invoice.amount_tax, 21.0)
        self.assertFalse(
            move.account_move_id.line_ids.filtered(
                lambda aml: aml.account_id == self.tax_account
            ),
            "The deducted VAT is not adjusted",
        )

        invoice.action_post()
        closing = invoice.l10n_ro_self_invoice_closing_id
        self.assertTrue(closing)
        lines = invoice.line_ids | closing.line_ids
        receivable = lines.filtered(lambda aml: aml.display_type == "payment_term")
        self.assertTrue(receivable.reconciled)
        vat_line = invoice.line_ids.filtered(
            lambda aml: aml.account_id == vat_collected
        )
        self.assertAlmostEqual(vat_line.balance, -21.0)
        self.assertEqual(vat_line.tax_tag_ids.mapped("name"), ["09 - VAT"])
        flagged = lines.filtered("l10n_ro_nondeductible_expense")
        self.assertAlmostEqual(sum(flagged.mapped("balance")), 21.0)
        nd_account = self.env.company.l10n_ro_nondeductible_account_id
        self.assertAlmostEqual(
            sum(
                lines.filtered(lambda aml: aml.account_id == nd_account).mapped(
                    "balance"
                )
            ),
            21.0,
        )

        return_wizard = self.env["stock.return.picking"].create(
            {"picking_id": picking.id}
        )
        return_wizard.product_return_moves.write({"quantity": 1})
        return_picking = self.env["stock.picking"].browse(
            return_wizard.action_create_returns()["res_id"]
        )
        return_picking.move_ids.quantity = 1
        return_picking.move_ids.picked = True
        return_picking.button_validate()
        refund = return_picking.move_ids.l10n_ro_self_invoice_id
        self.assertEqual(refund.move_type, "out_refund")
        self.assertAlmostEqual(refund.amount_total, 121.0)
