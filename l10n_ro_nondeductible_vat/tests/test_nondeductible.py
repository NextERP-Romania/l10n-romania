# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import importlib.util
from pathlib import Path

from odoo import Command
from odoo.tests import tagged

from odoo.addons.l10n_ro_stock_account.tests.common import TestROStockCommon


@tagged("post_install", "-at_install")
class TestNondeductibleRO(TestROStockCommon):
    @classmethod
    @TestROStockCommon.setup_country("ro")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        # The D300 grid of the non deductible VAT comes with the tax report
        # of the Romanian enterprise localization.
        tag_obj = cls.env["account.account.tag"]
        cls.tag_24_2 = tag_obj.search(
            [
                ("name", "=", "24_2 - VAT"),
                ("country_id", "=", cls.env.ref("base.ro").id),
                ("applicability", "=", "taxes"),
            ],
            limit=1,
        ) or tag_obj.create(
            {
                "name": "24_2 - VAT",
                "country_id": cls.env.ref("base.ro").id,
                "applicability": "taxes",
            }
        )
        cls.company._l10n_ro_nondeductible_setup()
        cls.situations = cls.env["account.nondeductible.situation"].search(
            [("company_id", "=", cls.company.id)]
        )
        cls.car = cls.situations.filtered(lambda s: s.sequence == 10)
        cls.personal = cls.situations.filtered(lambda s: s.sequence == 30)
        cls.gifts = cls.situations.filtered(lambda s: s.sequence == 60)
        ref = cls.company._l10n_ro_nd_ref
        cls.tvad_21 = ref("tvad_21")
        cls.tva_ned_21_50 = ref("tva_ned_21_50")
        cls.vat_6352 = cls.company._l10n_ro_nd_account("6352")
        cls.vat_4426 = cls.company._l10n_ro_nd_account("4426")
        cls.expense_6022 = cls.company._l10n_ro_nd_account("6022")

    def _balance(self, move, account):
        return sum(
            move.line_ids.filtered(lambda ml: ml.account_id == account).mapped(
                "balance"
            )
        )

    def test_setup(self):
        self.assertEqual(len(self.situations), 9)
        self.assertEqual(
            self.car.fiscal_position_id.map_tax(self.tvad_21), self.tva_ned_21_50
        )
        nd_100 = self.personal.fiscal_position_id.map_tax(self.tvad_21)
        self.assertEqual(
            nd_100.invoice_repartition_line_ids.filtered(
                lambda r: r.repartition_type == "tax"
            ).account_id,
            self.vat_6352,
        )
        self.assertEqual(
            self.gifts.fiscal_position_id.map_tax(self.tvad_21).type_tax_use, "sale"
        )
        # The regime of the bills does not map to the non deductible taxes.
        national = (
            self.env["account.chart.template"]
            .with_company(self.company)
            .ref("fiscal_position_template_1")
        )
        self.assertEqual(national.map_tax(self.tvad_21), self.tvad_21)
        self.assertNotIn(self.tva_ned_21_50, national.tax_ids)
        # Running it again does nothing.
        self.company._l10n_ro_nondeductible_setup()
        self.assertEqual(
            self.env["account.nondeductible.situation"].search_count(
                [("company_id", "=", self.company.id)]
            ),
            9,
        )

    def test_car_bill(self):
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.supplier_1.id,
                "invoice_date": "2026-01-15",
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Fuel",
                            "price_unit": 1000,
                            "account_id": self.expense_6022.id,
                            "tax_ids": [Command.set(self.tvad_21.ids)],
                            "nondeductible_situation_id": self.car.id,
                        }
                    )
                ],
            }
        )
        bill.action_post()
        self.assertEqual(bill.invoice_line_ids.tax_ids, self.tvad_21)
        adjustment = bill.nondeductible_move_ids
        self.assertEqual(adjustment.journal_id.code, "NDED")
        # The base of 1000 on the 50% non deductible tax: 105 deducted,
        # 105 on 6352.
        base = adjustment.line_ids.filtered(lambda ml: self.tva_ned_21_50 in ml.tax_ids)
        self.assertEqual(sum(base.mapped("balance")), 1000)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 105)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), -105)
        self.assertAlmostEqual(bill.invoice_line_ids.nondeductible_amount, 552.5)
        # The non deductible VAT on row 24.2 of the D300, the base stays on
        # row 24 (booked back and again on the same grid).
        nd_vat = adjustment.line_ids.filtered(lambda ml: ml.account_id == self.vat_6352)
        self.assertEqual(nd_vat.tax_tag_ids, self.tag_24_2)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 105)
        base_tags = self.tvad_21.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "base"
        ).tag_ids
        self.assertTrue(base_tags)
        self.assertAlmostEqual(self._tag_balance(adjustment, base_tags), 0)

    def _tag_balance(self, move, tags):
        return sum(
            move.line_ids.filtered(lambda ml: ml.tax_tag_ids & tags).mapped("balance")
        )

    def _bill(self, situation, amount=1000):
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.supplier_1.id,
                "invoice_date": "2026-01-15",
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Service",
                            "price_unit": amount,
                            "account_id": self.expense_6022.id,
                            "tax_ids": [Command.set(self.tvad_21.ids)],
                            "nondeductible_situation_id": situation.id,
                        }
                    )
                ],
            }
        )
        bill.action_post()
        return bill

    def test_repartition(self):
        def lines(tax):
            return sorted(
                (r.factor_percent, r.account_id.code[:4], r.use_in_tax_closing)
                for r in tax.invoice_repartition_line_ids
                if r.repartition_type == "tax"
            )

        self.assertEqual(
            lines(self.tva_ned_21_50),
            [(50, "4426", True), (50, "6352", False)],
        )
        nd_100 = self.personal.fiscal_position_id.map_tax(self.tvad_21)
        self.assertEqual(lines(nd_100), [(100, "6352", False)])
        for tax in self.tva_ned_21_50 | nd_100:
            nd_line = tax.invoice_repartition_line_ids.filtered(
                lambda r: r.account_id == self.vat_6352
            )
            self.assertEqual(nd_line.tag_ids, self.tag_24_2)

    def test_100_percent_situation(self):
        protocol = self.situations.filtered(lambda s: s.sequence == 70)
        self.assertEqual(protocol.fiscal_position_id, self.personal.fiscal_position_id)
        bill = self._bill(protocol)
        adjustment = bill.nondeductible_move_ids
        self.assertEqual(adjustment.journal_id.code, "NDED")
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 210)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), -210)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 210)
        # Reset to draft cancels the adjustment entry, posting books a new one.
        bill.button_draft()
        self.assertEqual(adjustment.state, "cancel")
        self.assertFalse(bill.nondeductible_move_ids)
        bill.action_post()
        self.assertNotEqual(bill.nondeductible_move_ids, adjustment)
        self.assertAlmostEqual(
            self._balance(bill.nondeductible_move_ids, self.vat_6352), 210
        )

    def test_upgrade_migration(self):
        """A database upgraded from 19.0.0.x: no situations, the 50% non
        deductible tax with the whole VAT in the tax closing (as rewritten by
        l10n_ro_accounting). The migration runs the setup once."""
        situation_obj = self.env["account.nondeductible.situation"].with_context(
            active_test=False
        )
        situation_obj.search([("company_id", "=", self.company.id)]).unlink()
        self.env["ir.model.data"].search(
            [
                ("module", "=", "l10n_ro_nondeductible_vat"),
                ("model", "=", "account.nondeductible.situation"),
            ]
        ).unlink()
        vat_4426 = self.vat_4426
        self.tva_ned_21_50.repartition_line_ids.filtered(
            lambda r: r.account_id == self.vat_6352
        ).unlink()
        self.tva_ned_21_50.repartition_line_ids.filtered(
            lambda r: r.repartition_type == "tax"
        ).write({"factor_percent": 100, "account_id": vat_4426.id})

        path = (
            Path(__file__).parents[1] / "migrations" / "19.0.2.0.1" / "post-migrate.py"
        )
        spec = importlib.util.spec_from_file_location("nd_post_migrate", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for _run in range(2):
            module.migrate(self.env.cr, "19.0.2.0.0")
            self.env.invalidate_all()
            self.assertEqual(
                situation_obj.search_count([("company_id", "=", self.company.id)]), 9
            )
        tax_lines = self.tva_ned_21_50.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "tax"
        )
        self.assertEqual(sorted(tax_lines.mapped("factor_percent")), [50.0, 50.0])
        self.assertEqual(tax_lines.account_id, vat_4426 | self.vat_6352)
        # No duplicate 100% non deductible tax.
        self.assertEqual(
            self.env["account.tax"].search_count(
                [
                    ("company_id", "=", self.company.id),
                    ("name", "=", self.tva_ned_21_50.name.replace("50%", "100%")),
                ]
            ),
            1,
        )

    def test_consumption_personal_use(self):
        self._receive(10, 100, 1)
        consume = self.company.l10n_ro_consume_location_id
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.location.warehouse_id.out_type_id.id,
                "location_id": self.location.id,
                "location_dest_id": consume.id,
                "nondeductible_situation_id": self.personal.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": self.product_fifo.id,
                            "product_uom_qty": 2,
                            "location_id": self.location.id,
                            "location_dest_id": consume.id,
                        }
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.move_ids.quantity = 2
        picking.move_ids.picked = True
        picking.button_validate()
        move = picking.move_ids
        self.assertEqual(move.l10n_ro_move_type, "consumption")
        adjustment = move.nondeductible_move_id
        self.assertTrue(adjustment)
        # The whole VAT deducted on the purchase goes to 6352.
        vat = 200 * 0.21
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), vat)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), -vat)
