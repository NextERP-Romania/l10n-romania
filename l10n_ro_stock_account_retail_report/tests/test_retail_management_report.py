# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from datetime import date
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_ro_stock_account_retail.tests.common import TestRetailCommon


@tagged("post_install", "-at_install")
class TestRetailManagementReport(TestRetailCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Wizard = cls.env["l10n.ro.stock.retail.management.wizard"]

    def _ledger(self, day, origin, cost, markup, vat, qty=0.0, ref="X"):
        return (
            self.env["l10n.ro.retail.markup.line"]
            .sudo()
            .create(
                {
                    "company_id": self.env.company.id,
                    "date": day,
                    "product_id": self.product_retail.id,
                    "location_id": self.loc_mag1.id,
                    "quantity": qty,
                    "cost": cost,
                    "markup": markup,
                    "vat": vat,
                    "origin_type": origin,
                    "reference": ref,
                }
            )
        )

    def _wizard(self, date_from, date_to, warehouse=None):
        return self.Wizard.create(
            {
                "warehouse_id": (warehouse or self.warehouse_mag1).id,
                "date_from": date_from,
                "date_to": date_to,
            }
        )

    # -- classification -------------------------------------------------
    def _row(self, **kw):
        row = {
            "date": date(2026, 12, 1),
            "origin_type": "move",
            "reference": "REF",
            "quantity": 1.0,
            "retail_value": 10.0,
            "picking_name": "WH/IN/1",
            "picking_code": "incoming",
            "pos_session_id": False,
            "src_usage": "supplier",
            "dst_usage": "internal",
        }
        row.update(kw)
        return row

    def test_classify_documents(self):
        classify = self.Wizard._classify
        cases = [
            ({}, "reception"),
            ({"quantity": -1, "retail_value": -10}, "supplier_return"),
            ({"picking_code": "internal"}, "transfer_in"),
            ({"picking_code": "internal", "quantity": -1}, "transfer_out"),
            ({"picking_code": "outgoing", "quantity": -1}, "delivery"),
            ({"picking_code": "outgoing"}, "customer_return"),
            ({"pos_session_id": 1, "quantity": -1}, "pos_sale"),
            ({"pos_session_id": 1}, "pos_return"),
            (
                {"picking_code": None, "src_usage": "inventory", "quantity": 2},
                "inventory_gain",
            ),
            (
                {"picking_code": None, "dst_usage": "inventory", "quantity": -2},
                "inventory_loss",
            ),
            ({"origin_type": "price_change"}, "price_increase"),
            ({"origin_type": "price_change", "retail_value": -3}, "price_decrease"),
            ({"origin_type": "opening"}, "opening"),
        ]
        for values, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(classify(self._row(**values))[0], expected)

    def test_pos_sales_are_one_line_per_session(self):
        """One session, one Z report: the sales of two sessions of the same
        day are two lines, those of one session one."""
        classify = self.Wizard._classify
        first = classify(self._row(pos_session_id=1, quantity=-1, picking_name="A"))
        again = classify(self._row(pos_session_id=1, quantity=-1, picking_name="B"))
        second = classify(self._row(pos_session_id=2, quantity=-1, picking_name="C"))
        self.assertEqual(first[1], again[1])
        self.assertNotEqual(first[1], second[1])

    # -- POS sales split like the Z report --------------------------------
    def _pos_session(self):
        if "pos.session" not in self.env:
            self.skipTest("point_of_sale is not installed")
        # the test user keeps the shop, not the till
        config = self.env["pos.config"].sudo().create({"name": "Casa MAG1"})
        return self.env["pos.session"].sudo().create({"config_id": config.id})

    def test_pos_sale_lines_start_with_the_z_report_and_add_up(self):
        session = self._pos_session()
        doc = {
            "kind": "pos_sale",
            "date": date(2026, 12, 31),
            "document": str(session.id),
            "partner": "",
            "amount": 7317.05,
            "label": "POS sales (Z report)",
        }
        split = {
            "collected": 6957.98,
            "pos_services": 0.0,
            "pos_promotion": 317.08,
            "pos_discount": 0.0,
        }
        wizard = self._wizard("2026-12-31", "2026-12-31")
        with patch.object(type(wizard), "_pos_sale_split", return_value=split):
            lines = wizard._pos_sale_lines(
                doc, session.id, set(), True, wizard._kind_labels()
            )
        self.assertEqual(
            [line["kind"] for line in lines],
            ["pos_sale", "pos_promotion", "pos_combo"],
        )
        self.assertEqual(lines[0]["amount"], 6957.98)
        self.assertTrue(lines[0]["document"].startswith(session.name))
        # the free bags of a combo: what is left once the rest is explained
        self.assertAlmostEqual(lines[2]["amount"], 41.99, places=2)
        self.assertAlmostEqual(sum(line["amount"] for line in lines), 7317.05, places=2)

    def test_pos_sale_split_reads_the_order_lines(self):
        session = self._pos_session()
        service = (
            self.env["product.product"]
            .sudo()
            .create({"name": "Ambalare", "type": "service", "list_price": 5.0})
        )

        def line(product, qty, price, discount=0.0):
            total = qty * price * (1 - discount / 100)
            return (
                0,
                0,
                {
                    "product_id": product.id,
                    "qty": qty,
                    "price_unit": price,
                    "discount": discount,
                    "price_subtotal": total,
                    "price_subtotal_incl": total,
                    "tax_ids": [(6, 0, [])],
                },
            )

        order = (
            self.env["pos.order"]
            .sudo()
            .create(
                {
                    "session_id": session.id,
                    "amount_tax": 0.0,
                    "amount_total": 95.0,
                    "amount_paid": 95.0,
                    "amount_return": 0.0,
                    "lines": [
                        line(self.product_retail, 1, 100.0, discount=10.0),
                        line(service, 1, 5.0),
                    ],
                }
            )
        )
        split = self.Wizard._pos_sale_split(order)
        self.assertAlmostEqual(split["collected"], 95.0)
        self.assertAlmostEqual(split["pos_services"], -5.0)
        self.assertAlmostEqual(split["pos_discount"], 10.0)
        self.assertAlmostEqual(split["pos_promotion"], 0.0)

    # -- figures --------------------------------------------------------
    def test_balances_from_the_ledger(self):
        self._ledger("2026-11-15", "opening", 100, 50, 30, qty=2, ref="OPEN")
        self._ledger("2026-12-02", "price_change", 0, 8, 2, ref="PV/1")
        self._ledger("2026-12-03", "price_change", 0, -4, -1, ref="PV/2")
        self._ledger("2026-12-20", "price_change", 0, 40, 10, ref="PV/LATE")
        data = self._wizard("2026-12-01", "2026-12-10")._report_data()
        self.assertEqual(data["opening"], 180.0)
        self.assertEqual(
            [(d["kind"], d["amount"]) for d in data["entries"]],
            [("price_increase", 10.0)],
        )
        self.assertEqual(
            [(d["kind"], d["amount"]) for d in data["exits"]],
            [("price_decrease", 5.0)],
        )
        self.assertEqual(data["closing"], 185.0)
        self.assertEqual(data["closing"], data["ledger_closing"])

    def test_pdf_renders(self):
        self._ledger("2026-12-02", "opening", 10, 5, 3, qty=1, ref="OPEN")
        self.env.company.external_report_layout_id = self.env.ref(
            "web.external_layout_standard"
        )
        wizard = self._wizard("2026-12-01", "2026-12-31")
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "l10n_ro_stock_account_retail_report.action_report_retail_management",
            wizard.ids,
        )
        self.assertIn(b"OPEN", html)
        self.assertEqual(wizard.action_print()["type"], "ir.actions.report")

    def test_dates_must_be_ordered(self):
        with self.assertRaises(UserError):
            self._wizard("2026-12-10", "2026-12-01")

    # -- reconciliation -------------------------------------------------
    def test_reconciliation_uses_the_shop_accounts(self):
        """Each shop is compared on its own 371/378/4428, resolved per
        (location, product) row: the other shop's accounts never show up
        and the ledger matches the general ledger."""
        self._set_initial_stock(self.loc_mag1, self.product_retail, 10)
        self._set_initial_stock(self.loc_mag2, self.product_retail, 3)
        today = fields.Date.context_today(self.Wizard)
        data = self._wizard(today, today)._report_data()
        rows = {row["code"]: row for row in data["reconciliation"]}
        self.assertEqual(set(rows), {"371", "378", "4428"})
        self.assertIn("371mag1", rows["371"]["account"])
        self.assertIn("378mag1", rows["378"]["account"])
        self.assertIn("4428mag1", rows["4428"]["account"])
        self.assertAlmostEqual(rows["371"]["ledger"], 1190.0, places=2)
        self.assertAlmostEqual(rows["378"]["ledger"], 500.0, places=2)
        self.assertAlmostEqual(rows["4428"]["ledger"], 190.0, places=2)
        for row in rows.values():
            self.assertFalse(row["shared"])
            self.assertAlmostEqual(row["difference"], 0.0, places=2)
        self.assertAlmostEqual(data["closing"], 1190.0, places=2)

    def test_reconciliation_skips_non_stock_accounts(self):
        """A product whose category stock account is not a 371 (a deposit
        kept on a liability account) never gets a reconciliation row."""
        deposit_account = self.env["account.account"].create(
            {
                "name": "Deposits",
                "code": "4629dep",
                "account_type": "liability_current",
                "reconcile": True,
            }
        )
        category = self.product_retail.categ_id.copy(
            {"property_stock_valuation_account_id": deposit_account.id}
        )
        deposit = self.env["product.product"].create(
            {"name": "Deposit", "is_storable": True, "categ_id": category.id}
        )
        self._set_initial_stock(self.loc_mag1, self.product_retail, 10)
        self.env["l10n.ro.retail.markup.line"].sudo().create(
            {
                "company_id": self.env.company.id,
                "date": fields.Date.context_today(self.Wizard),
                "product_id": deposit.id,
                "location_id": self.loc_mag1.id,
                "quantity": 5,
                "cost": 2.5,
                "markup": 0.0,
                "vat": 0.0,
                "origin_type": "move",
                "reference": "DEPOSIT",
            }
        )
        today = fields.Date.context_today(self.Wizard)
        rows = self._wizard(today, today)._report_data()["reconciliation"]
        self.assertEqual({row["code"] for row in rows}, {"371", "378", "4428"})
        self.assertFalse(
            [row for row in rows if deposit_account.code in row["account"]]
        )


@tagged("post_install", "-at_install")
class TestCostManagementReport(TestRetailCommon):
    """A shop kept at cost prints the same paper, from its stock moves."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Wizard = cls.env["l10n.ro.stock.retail.management.wizard"]
        cls.depot = cls.env["stock.warehouse"].create(
            {"name": "Magazin la cost", "code": "MCO"}
        )
        cls.depot_loc = cls.depot.lot_stock_id

    def _wizard(self, date_from, date_to):
        return self.Wizard.create(
            {
                "warehouse_id": self.depot.id,
                "date_from": date_from,
                "date_to": date_to,
            }
        )

    def _stock_value(self):
        quants = self.env["stock.quant"].search(
            [("location_id", "child_of", self.depot.view_location_id.id)]
        )
        return sum(quants.mapped("value"))

    def test_a_shop_without_retail_locations_is_reported_at_cost(self):
        today = fields.Date.context_today(self.Wizard)
        self.assertEqual(self._wizard(today, today).valuation, "cost")
        self.assertEqual(
            self.Wizard.create(
                {
                    "warehouse_id": self.warehouse_mag1.id,
                    "date_from": today,
                    "date_to": today,
                }
            ).valuation,
            "retail",
        )

    def test_entries_and_exits_at_cost(self):
        self._set_initial_stock(self.depot_loc, self.product_retail, 10)
        self._do_purchase_receipt(self.depot, self.product_retail, 5, 60.0)
        self._do_sale_delivery(self.depot, self.product_retail, 3, 100.0)
        self._do_transfer(self.depot_loc, self.loc_mag1, self.product_retail, 2)
        today = fields.Date.context_today(self.Wizard)
        data = self._wizard(today, today)._report_data()

        self.assertEqual(data["opening"], 0.0)
        self.assertEqual(
            {d["kind"] for d in data["entries"]}, {"inventory_gain", "reception"}
        )
        self.assertEqual(
            {d["kind"] for d in data["exits"]}, {"delivery", "transfer_out"}
        )
        reception = next(d for d in data["entries"] if d["kind"] == "reception")
        self.assertAlmostEqual(reception["amount"], 300.0, places=2)
        self.assertAlmostEqual(
            data["closing"], data["total_in"] - data["total_out"], places=2
        )
        # what is left on the shelf, at the cost it stands at
        self.assertAlmostEqual(data["closing"], self._stock_value(), places=2)
        self.assertTrue(data["reconciliation"])

    def test_the_next_day_opens_with_the_closing_balance(self):
        self._set_initial_stock(self.depot_loc, self.product_retail, 4)
        today = fields.Date.context_today(self.Wizard)
        closing = self._wizard(today, today)._report_data()["closing"]
        tomorrow = fields.Date.add(today, days=1)
        data = self._wizard(tomorrow, tomorrow)._report_data()
        self.assertEqual(data["opening"], closing)
        self.assertFalse(data["entries"] or data["exits"])

    def test_a_move_inside_the_shop_changes_nothing(self):
        self._set_initial_stock(self.depot_loc, self.product_retail, 4)
        shelf = self.env["stock.location"].create(
            {"name": "Raft", "location_id": self.depot_loc.id, "usage": "internal"}
        )
        self._do_transfer(self.depot_loc, shelf, self.product_retail, 1)
        today = fields.Date.context_today(self.Wizard)
        data = self._wizard(today, today)._report_data()
        self.assertEqual([d["kind"] for d in data["entries"]], ["inventory_gain"])
        self.assertFalse(data["exits"])

    def test_cost_pdf_renders(self):
        self._set_initial_stock(self.depot_loc, self.product_retail, 2)
        today = fields.Date.context_today(self.Wizard)
        wizard = self._wizard(today, today)
        pdf, _type = self.env["ir.actions.report"]._render_qweb_pdf(
            "l10n_ro_stock_account_retail_report.action_report_retail_management",
            wizard.ids,
        )
        self.assertTrue(pdf)
