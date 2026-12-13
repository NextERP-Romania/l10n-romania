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
        ro = cls.env.ref("base.ro")
        tag_obj = cls.env["account.account.tag"]
        cls.tag_24_2 = tag_obj.search(
            [
                ("name", "=", "24_2 - VAT"),
                ("country_id", "=", ro.id),
                ("applicability", "=", "taxes"),
            ],
            limit=1,
        ) or tag_obj.create(
            {"name": "24_2 - VAT", "country_id": ro.id, "applicability": "taxes"}
        )
        cls.company._l10n_ro_nondeductible_setup()
        cls.situations = cls.env["account.nondeductible.situation"].search(
            [("company_id", "=", cls.company.id)]
        )
        cls.car = cls.situations.filtered(lambda s: s.sequence == 10)
        cls.personal = cls.situations.filtered(lambda s: s.sequence == 30)
        cls.gifts = cls.situations.filtered(lambda s: s.sequence == 60)
        cls.protocol = cls.situations.filtered(lambda s: s.sequence == 70)
        cls.exempt = cls.situations.filtered(lambda s: s.sequence == 100)
        ref = cls.company._l10n_ro_nd_ref
        cls.tvad_21 = ref("tvad_21")
        cls.tva_ned_21_50 = ref("tva_ned_21_50")
        cls.vat_6352 = cls.company._l10n_ro_nd_account("6352")
        cls.vat_4426 = cls.company._l10n_ro_nd_account("4426")
        cls.expense_6022 = cls.company._l10n_ro_nd_account("6022")
        cls.tag_24 = cls.tvad_21.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "tax"
        ).tag_ids
        cls.base_tags = cls.tvad_21.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "base"
        ).tag_ids

    def _balance(self, move, account):
        return sum(
            move.line_ids.filtered(lambda ml: ml.account_id == account).mapped(
                "balance"
            )
        )

    def _tag_balance(self, move, tags):
        return sum(
            move.line_ids.filtered(lambda ml: ml.tax_tag_ids & tags).mapped("balance")
        )

    def _bill(self, situation, amount=1000, tax=None):
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.supplier_1.id,
                "invoice_date": "2026-01-15",
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Fuel",
                            "price_unit": amount,
                            "account_id": self.expense_6022.id,
                            "tax_ids": [Command.set((tax or self.tvad_21).ids)],
                            "nondeductible_situation_id": situation.id,
                        }
                    )
                ],
            }
        )
        bill.action_post()
        return bill

    def test_setup(self):
        self.assertEqual(len(self.situations), 10)
        self.assertEqual(self.car.vat_nondeductible_percent, 50)
        self.assertEqual(
            self.car.fiscal_position_id.map_tax(self.tvad_21), self.tva_ned_21_50
        )
        self.assertEqual(self.protocol.vat_nondeductible_percent, 100)
        tva_ned_21_100 = self.company._l10n_ro_nd_ref("tva_ned_21_100")
        self.assertTrue(tva_ned_21_100)
        self.assertEqual(
            self.protocol.fiscal_position_id.map_tax(self.tvad_21), tva_ned_21_100
        )
        self.assertFalse(
            self.situations.filtered(lambda s: s.sequence == 20).fiscal_position_id
        )
        nd_rep = tva_ned_21_100.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "tax"
        )
        # The non deductible half of the 50% tax is reported on row 24.2,
        # the deductible half on row 24.
        half_lines = self.tva_ned_21_50.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "tax"
        )
        self.assertEqual(
            half_lines.filtered(lambda r: r.account_id == self.vat_6352).tag_ids,
            self.tag_24_2,
        )
        self.assertEqual(
            half_lines.filtered(lambda r: r.account_id == self.vat_4426).tag_ids,
            self.tag_24,
        )
        # The whole VAT (a 100% tax of the chart is kept as it is).
        self.assertEqual(sum(nd_rep.mapped("factor_percent")), 100)
        # The national position of the chart still keeps the regular tax.
        self.assertEqual(
            self.env["account.chart.template"]
            .with_company(self.company)
            .ref("fiscal_position_template_1")
            .map_tax(self.tvad_21),
            self.tvad_21,
        )
        taxes = self.env["account.tax"].with_context(active_test=False)
        positions = self.situations.fiscal_position_id
        tax_count = taxes.search_count([("company_id", "=", self.company.id)])
        self.assertEqual(
            self.gifts.fiscal_position_id.map_tax(self.tvad_21).type_tax_use, "sale"
        )
        # The non deductible taxes of the chart are left alone.
        national = (
            self.env["account.chart.template"]
            .with_company(self.company)
            .ref("fiscal_position_template_1")
        )
        self.assertEqual(national.map_tax(self.tvad_21), self.tvad_21)
        # Running it again does nothing.
        self.company._l10n_ro_nondeductible_setup()
        self.assertEqual(
            self.env["account.nondeductible.situation"].search_count(
                [("company_id", "=", self.company.id)]
            ),
            10,
        )
        self.assertEqual(
            taxes.search_count([("company_id", "=", self.company.id)]), tax_count
        )
        self.assertEqual(self.situations.fiscal_position_id, positions)

    def test_situation_names_translated(self):
        """The standard situations get their name in the installed languages,
        a situation renamed by the user keeps its name."""
        self.env["res.lang"]._activate_lang("ro_RO")
        self.personal.name = "Own use"
        self.company._l10n_ro_nd_translate_situations()
        self.assertEqual(
            self.car.with_context(lang="ro_RO").name, "Autoturism cu folosință mixtă"
        )
        self.assertEqual(self.car.with_context(lang="en_US").name, "Car with mixed use")
        self.assertEqual(self.personal.with_context(lang="ro_RO").name, "Own use")

    def test_saft_tax_of_the_situation(self):
        """The VAT of a mixed use car bill is reported in the D406 with the
        50% non deductible tax (its SAF-T code), the deductible VAT and the
        D300 grids of the bill and of the adjustment entry are unchanged."""
        bill = self._bill(self.car)
        line = bill.invoice_line_ids
        line_obj = self.env["account.move.line"]
        self.assertEqual(
            line_obj._l10n_ro_saft_tax_map(bill.line_ids.ids),
            {(line.id, self.tvad_21.id): self.tva_ned_21_50},
        )
        # The bill keeps the regular tax: 210 deductible VAT on row 24.
        self.assertEqual(line.tax_ids, self.tvad_21)
        self.assertAlmostEqual(self._tag_balance(bill, self.tag_24), 210)
        adjustment = bill.nondeductible_move_ids
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24), -105)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 105)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 105)
        # Without a situation, the regular tax.
        plain = self._bill(self.env["account.nondeductible.situation"])
        self.assertFalse(line_obj._l10n_ro_saft_tax_map(plain.line_ids.ids))
        # A protocol expense: the 100% non deductible tax.
        protocol = self._bill(self.protocol)
        self.assertEqual(
            list(line_obj._l10n_ro_saft_tax_map(protocol.line_ids.ids).values()),
            [self.company._l10n_ro_nd_ref("tva_ned_21_100")],
        )

    def test_positions_migration(self):
        """Databases of 19.0.2.0.4 (situations without fiscal position): the
        migration links them, once, without new taxes or positions."""
        self.situations.write({"fiscal_position_id": False})
        self.gifts.fiscal_position_id = self.company._l10n_ro_nd_get(
            "account.fiscal.position", "position_gift"
        )
        position_obj = self.env["account.fiscal.position"].with_context(
            active_test=False
        )
        taxes = self.env["account.tax"].with_context(active_test=False)
        counts = None
        for _run in range(2):
            self._run_migration("19.0.2.0.5")
            new_counts = (
                position_obj.search_count([("company_id", "=", self.company.id)]),
                taxes.search_count([("company_id", "=", self.company.id)]),
            )
            self.assertEqual(counts or new_counts, new_counts)
            counts = new_counts
            self.assertEqual(
                self.car.fiscal_position_id.map_tax(self.tvad_21), self.tva_ned_21_50
            )
            for situation in self.situations.filtered(
                lambda s: s.vat_nondeductible_percent == 100
            ):
                self.assertEqual(
                    situation.fiscal_position_id,
                    self.protocol.fiscal_position_id,
                )

    def _account(self, code, name):
        return self.env["account.account"].create(
            {
                "code": code,
                "name": name,
                "account_type": "expense",
                "company_ids": [Command.set(self.company.ids)],
            }
        )

    def test_car_bill_company_account(self):
        """50% of the VAT onto the non deductible VAT account of the company
        (635 by default), row 24.2; the base stays on row 24."""
        self.assertEqual(
            self.company.l10n_ro_nondeductible_vat_account_id, self.vat_6352
        )
        bill = self._bill(self.car)
        self.assertEqual(bill.invoice_line_ids.tax_ids, self.tvad_21)
        self.assertFalse(bill.invoice_line_ids.nondeductible_warning)
        adjustment = bill.nondeductible_move_ids
        self.assertEqual(adjustment.journal_id.code, "NDED")
        self.assertEqual(adjustment.state, "posted")
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), -105)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 105)
        nd_line = adjustment.line_ids.filtered(
            lambda ml: ml.tax_tag_ids == self.tag_24_2
        )
        self.assertEqual(nd_line.account_id, self.vat_6352)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 105)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24), -105)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.base_tags), 0)
        self.assertAlmostEqual(bill.invoice_line_ids.nondeductible_amount, 552.5)

    def test_vat_nondeductible_expense_deductible(self):
        """Purchases for exempt supplies: all the VAT is not deductible (635,
        row 24.2), but the expense, and the VAT it becomes, are deductible
        for the profit tax."""
        self.assertEqual(self.exempt.vat_treatment, "nondeductible")
        self.assertEqual(self.exempt.expense_treatment, "deductible")
        bill = self._bill(self.exempt)
        adjustment = bill.nondeductible_move_ids
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), -210)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 210)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 210)
        self.assertAlmostEqual(self._balance(adjustment, self.expense_6022), 0)
        self.assertAlmostEqual(bill.invoice_line_ids.nondeductible_amount, 0)
        # The non deductible VAT set apart as a non deductible expense.
        self.exempt.vat_expense_treatment = "nondeductible"
        bill = self._bill(self.exempt)
        self.assertAlmostEqual(bill.invoice_line_ids.nondeductible_amount, 210)

    def test_profit_tax_only(self):
        """Booking set to the profit tax only: no adjustment entry, the non
        deductible amount is still computed."""
        self.protocol.booking_mode = "report"
        bill = self._bill(self.protocol)
        self.assertFalse(bill.nondeductible_move_ids)
        self.assertAlmostEqual(bill.invoice_line_ids.nondeductible_amount, 1210)

    def _car_with_account_mapping(self):
        """Car with mixed use (50% VAT, 50% expense) whose fiscal position
        moves the fuel expense 6022 to its non deductible account."""
        nd_expense = self._account("602298", "Fuel - non deductible expense")
        self.car.fiscal_position_id.account_ids = [
            Command.create(
                {
                    "account_src_id": self.expense_6022.id,
                    "account_dest_id": nd_expense.id,
                }
            )
        ]
        return nd_expense

    def _check_car_entry(self, adjustment, nd_expense, sign=1):
        """The whole adjustment entry of a car bill of 1000 + 21% VAT."""
        self.assertEqual(adjustment.state, "posted")
        self.assertEqual(adjustment.journal_id.code, "NDED")
        self.assertAlmostEqual(sum(adjustment.line_ids.mapped("balance")), 0)
        # VAT: 50% of 210 out of 4426 (row 24) onto 6352 (row 24.2).
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), -105 * sign)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 105 * sign)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24), -105 * sign)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 105 * sign)
        vat_lines = adjustment.line_ids.filtered(
            lambda ml: ml.account_id in (self.vat_4426 | self.vat_6352)
        )
        self.assertFalse(vat_lines.tax_ids)
        self.assertEqual(
            adjustment.line_ids.filtered(
                lambda ml: ml.account_id == self.vat_6352
            ).tax_tag_ids,
            self.tag_24_2,
        )
        # Expense: 50% of the base moved 6022 to the non deductible account,
        # the base of the D300 (row 24) unchanged.
        self.assertAlmostEqual(
            self._balance(adjustment, self.expense_6022), -500 * sign
        )
        self.assertAlmostEqual(self._balance(adjustment, nd_expense), 500 * sign)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.base_tags), 0)

    def test_car_entry_vat_and_expense(self):
        """50%: one entry with the VAT (account and grids) and the non
        deductible expense moved to its account."""
        nd_expense = self._car_with_account_mapping()
        bill = self._bill(self.car)
        self.assertFalse(bill.invoice_line_ids.nondeductible_warning)
        # The bill itself is not changed.
        self.assertAlmostEqual(self._balance(bill, self.expense_6022), 1000)
        self.assertAlmostEqual(self._balance(bill, self.vat_4426), 210)
        self._check_car_entry(bill.nondeductible_move_ids, nd_expense)
        # Profit tax: 50% of the expense and of the non deductible VAT.
        self.assertAlmostEqual(bill.invoice_line_ids.nondeductible_amount, 552.5)

    def test_car_entry_refund(self):
        """A refund of the car bill books the entry the other way."""
        nd_expense = self._car_with_account_mapping()
        bill = self._bill(self.car)
        refund = bill._reverse_moves([{"invoice_date": "2026-01-20"}])
        refund.action_post()
        self.assertEqual(refund.invoice_line_ids.nondeductible_situation_id, self.car)
        self._check_car_entry(refund.nondeductible_move_ids, nd_expense, sign=-1)
        self.assertAlmostEqual(refund.invoice_line_ids.nondeductible_amount, -552.5)

    def test_car_entry_storno(self):
        """Storno accounting: the amounts taken out of 4426 and 6022 are
        negative amounts on their own side, the balances do not change."""
        self.company.account_storno = True
        nd_expense = self._car_with_account_mapping()
        adjustment = self._bill(self.car).nondeductible_move_ids
        self._check_car_entry(adjustment, nd_expense)
        for account in (self.vat_4426, self.expense_6022):
            lines = adjustment.line_ids.filtered(
                lambda ml, a=account: ml.account_id == a and ml.balance < 0
            )
            self.assertTrue(lines)
            self.assertTrue(all(lines.mapped("is_storno")))
            self.assertAlmostEqual(sum(lines.mapped("credit")), 0)

    def test_car_entry_expense_not_moved(self):
        """Not moving the expense: only the VAT is booked."""
        nd_expense = self._car_with_account_mapping()
        self.car.move_expense_account = False
        bill = self._bill(self.car)
        adjustment = bill.nondeductible_move_ids
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 105)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 105)
        self.assertAlmostEqual(self._balance(adjustment, nd_expense), 0)
        self.assertAlmostEqual(self._balance(adjustment, self.expense_6022), 0)
        self.assertAlmostEqual(bill.invoice_line_ids.nondeductible_amount, 552.5)

    def test_car_entry_expense_deductible(self):
        """50% VAT not deductible, expense deductible: the VAT is booked,
        the expense is not moved and nothing is non deductible for the
        profit tax."""
        nd_expense = self._car_with_account_mapping()
        self.car.expense_treatment = "deductible"
        bill = self._bill(self.car)
        adjustment = bill.nondeductible_move_ids
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), -105)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 105)
        self.assertAlmostEqual(self._balance(adjustment, nd_expense), 0)
        self.assertAlmostEqual(bill.invoice_line_ids.nondeductible_amount, 0)

    def test_line_account_counterpart(self):
        """The non deductible account of the account of the line (602 to
        602202) comes before the account of the company."""
        nd_602 = self._account("602299", "Fuel - non deductible VAT")
        self.expense_6022.l10n_ro_nondeductible_account_id = nd_602
        adjustment = self._bill(self.car).nondeductible_move_ids
        # The non deductible VAT and the non deductible expense both go to
        # the non deductible account of 6022.
        self.assertAlmostEqual(self._balance(adjustment, nd_602), 105 + 500)
        self.assertAlmostEqual(self._balance(adjustment, self.expense_6022), -500)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 0)
        self.assertEqual(
            adjustment.line_ids.filtered(
                lambda ml: ml.account_id == nd_602
            ).tax_tag_ids,
            self.tag_24_2,
        )

    def test_car_entry_account_field(self):
        """No account mapping on the fiscal position: the non deductible
        account set on 6022 receives the expense moved and the non deductible
        VAT, with the same grids as through the fiscal position."""
        self.assertFalse(self.car.fiscal_position_id.account_ids)
        nd_expense = self._account("602297", "Fuel - non deductible")
        self.expense_6022.l10n_ro_nondeductible_account_id = nd_expense
        bill = self._bill(self.car)
        self.assertFalse(bill.invoice_line_ids.nondeductible_warning)
        adjustment = bill.nondeductible_move_ids
        self.assertAlmostEqual(sum(adjustment.line_ids.mapped("balance")), 0)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), -105)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 0)
        self.assertAlmostEqual(self._balance(adjustment, self.expense_6022), -500)
        self.assertAlmostEqual(self._balance(adjustment, nd_expense), 605)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24), -105)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 105)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.base_tags), 0)
        self.assertAlmostEqual(bill.invoice_line_ids.nondeductible_amount, 552.5)
        # Not moving the expense: only the VAT goes to the account.
        self.car.move_expense_account = False
        adjustment = self._bill(self.car).nondeductible_move_ids
        self.assertAlmostEqual(self._balance(adjustment, nd_expense), 105)
        self.assertAlmostEqual(self._balance(adjustment, self.expense_6022), 0)

    def test_car_entry_vat_not_on_expense_account(self):
        """The non deductible VAT kept off the account of the expense: the
        expense moves to the non deductible account of 6022, the VAT goes to
        the account of the company (635), still on row 24.2."""
        nd_expense = self._account("602297", "Fuel - non deductible")
        self.expense_6022.l10n_ro_nondeductible_account_id = nd_expense
        self.car.vat_on_expense_account = False
        bill = self._bill(self.car)
        adjustment = bill.nondeductible_move_ids
        self.assertAlmostEqual(sum(adjustment.line_ids.mapped("balance")), 0)
        self.assertAlmostEqual(self._balance(adjustment, nd_expense), 500)
        self.assertAlmostEqual(self._balance(adjustment, self.expense_6022), -500)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 105)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), -105)
        self.assertEqual(
            adjustment.line_ids.filtered(
                lambda ml: ml.account_id == self.vat_6352
            ).tax_tag_ids,
            self.tag_24_2,
        )
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24), -105)
        self.assertAlmostEqual(bill.invoice_line_ids.nondeductible_amount, 552.5)

    def test_car_entry_position_before_account_field(self):
        """Both set: the account mapping of the fiscal position moves the
        expense, the account field still receives the non deductible VAT."""
        nd_expense = self._car_with_account_mapping()
        nd_vat = self._account("602296", "Fuel - non deductible VAT")
        self.expense_6022.l10n_ro_nondeductible_account_id = nd_vat
        adjustment = self._bill(self.car).nondeductible_move_ids
        self.assertAlmostEqual(self._balance(adjustment, nd_expense), 500)
        self.assertAlmostEqual(self._balance(adjustment, nd_vat), 105)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 105)

    def test_situation_account(self):
        """The account of the situation comes first; 100% of the VAT; reset
        to draft."""
        nd_602 = self._account("602299", "Fuel - non deductible VAT")
        self.expense_6022.l10n_ro_nondeductible_account_id = nd_602
        protocol_vat = self._account("635900", "Protocol - non deductible VAT")
        self.protocol.vat_account_id = protocol_vat
        bill = self._bill(self.protocol)
        adjustment = bill.nondeductible_move_ids
        self.assertAlmostEqual(self._balance(adjustment, protocol_vat), 210)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), -210)
        # The expense (100% non deductible) still goes to the account of 6022.
        self.assertAlmostEqual(self._balance(adjustment, nd_602), 1000)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 210)
        # Reset to draft cancels the adjustment entry, posting books a new one.
        bill.button_draft()
        self.assertEqual(adjustment.state, "cancel")
        self.assertFalse(bill.nondeductible_move_ids)
        bill.action_post()
        self.assertNotEqual(bill.nondeductible_move_ids, adjustment)
        self.assertAlmostEqual(
            self._balance(bill.nondeductible_move_ids, protocol_vat), 210
        )

    def test_legacy_tax_mapping(self):
        """A situation without a VAT percent keeps the tax mapping."""
        position = self.env["account.fiscal.position"].create(
            {"name": "ND 50 legacy", "company_id": self.company.id}
        )
        self.tva_ned_21_50.write(
            {
                "original_tax_ids": [Command.set(self.tvad_21.ids)],
                "fiscal_position_ids": [Command.set(position.ids)],
            }
        )
        self.car.write(
            {"vat_nondeductible_percent": 0, "fiscal_position_id": position.id}
        )
        bill = self._bill(self.car)
        base = bill.nondeductible_move_ids.line_ids.filtered(
            lambda ml: self.tva_ned_21_50 in ml.tax_ids
        )
        self.assertEqual(sum(base.mapped("balance")), 1000)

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
        # The whole VAT deducted on the purchase goes to 635.
        vat = 200 * 0.21
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), -vat)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), vat)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), vat)

    def test_upgrade_migration(self):
        """A database upgraded from 19.0.0.x has no situations: the
        migration runs the setup, once."""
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
                situation_obj.search_count([("company_id", "=", self.company.id)]), 10
            )

    def test_upgrade_from_2_0_0(self):
        """Situations of the 19.0.2.0.0 setup (no external id, no VAT
        percent) are kept and get their VAT percent."""
        self.env["ir.model.data"].search(
            [
                ("module", "=", "l10n_ro_nondeductible_vat"),
                ("model", "=", "account.nondeductible.situation"),
                (
                    "res_id",
                    "in",
                    self.situations.filtered(lambda s: s.sequence <= 60).ids,
                ),
            ]
        ).unlink()
        (self.car | self.personal).vat_nondeductible_percent = 0
        self.company._l10n_ro_nondeductible_setup()
        self.assertEqual(
            self.env["account.nondeductible.situation"].search_count(
                [("company_id", "=", self.company.id)]
            ),
            10,
        )
        self.assertEqual(self.car.vat_nondeductible_percent, 50)
        self.assertEqual(self.personal.vat_nondeductible_percent, 100)

    def test_self_invoice_tax_without_external_id(self):
        """A self-invoice tax left without its external id (older setup) is
        taken over by the setup, not created a second time."""
        data = self.env["ir.model.data"].search(
            [
                ("module", "=", "account"),
                ("name", "=like", f"{self.company.id}_l10n_ro_tvac_%_autof"),
            ]
        )
        self.assertTrue(data)
        taxes = self.env["account.tax"].browse(data.mapped("res_id"))
        data.unlink()
        self.company._l10n_ro_nondeductible_setup()
        data = self.env["ir.model.data"].search(
            [
                ("module", "=", "account"),
                ("name", "=like", f"{self.company.id}_l10n_ro_tvac_%_autof"),
            ]
        )
        self.assertEqual(self.env["account.tax"].browse(data.mapped("res_id")), taxes)

    def test_revert_taxes_of_2_0_1(self):
        """19.0.2.0.1 put the non deductible VAT on 6352 with the 24_2 grid
        through the taxes; the 19.0.2.0.2 migration undoes it."""
        nd_line = self.tva_ned_21_50.invoice_repartition_line_ids.filtered(
            lambda r: r.account_id == self.vat_6352
        )
        nd_line.tag_ids = self.tag_24_2
        copy = self.tva_ned_21_50.copy({"name": "21% ND 100% (2.0.1)"})
        self.company._l10n_ro_nd_set(copy, "tva_ned_21_100")
        position = self.env["account.fiscal.position"].create(
            {"name": "Non deductible 50%", "company_id": self.company.id}
        )
        self.company._l10n_ro_nd_set(position, "position_50")
        self.car.write(
            {"fiscal_position_id": position.id, "vat_nondeductible_percent": 0}
        )

        path = (
            Path(__file__).parents[1] / "migrations" / "19.0.2.0.2" / "post-migrate.py"
        )
        spec = importlib.util.spec_from_file_location("nd_post_migrate_2", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, "19.0.2.0.1")
        self.env.invalidate_all()

        # Untagged by the revert, tagged again (row 24.2) by the setup.
        self.assertEqual(nd_line.tag_ids, self.tag_24_2)
        self.assertEqual(
            sorted(
                self.tva_ned_21_50.invoice_repartition_line_ids.filtered(
                    lambda r: r.repartition_type == "tax"
                ).mapped("factor_percent")
            ),
            [50.0, 50.0],
        )
        # The 2.0.1 copy stays archived (the chart's 100% tax is used) and
        # the setup run by the migration links the 50% position again.
        self.assertNotEqual(self.company._l10n_ro_nd_ref("tva_ned_21_100"), copy)
        self.assertFalse(copy.active)
        self.assertEqual(self.car.fiscal_position_id, position)
        self.assertTrue(position.active)
        self.assertEqual(self.car.vat_nondeductible_percent, 50)
        adjustment = self._bill(self.car).nondeductible_move_ids
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 105)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 105)

    # ------------------------------------------------------------------
    # Self-invoice journal
    # ------------------------------------------------------------------
    def _autof(self):
        return self.env["account.journal"].search(
            [("company_id", "=", self.company.id), ("code", "=", "AUTOF")]
        )

    def _autof_decision_lines(self, journal):
        if "l10n.ro.numbering.decision.line" not in self.env:
            return None
        return (
            self.env["l10n.ro.numbering.decision.line"]
            .with_context(active_test=False)
            .search([("journal_id", "=", journal.id)])
        )

    def _assert_autof(self, journal):
        self.assertEqual(len(journal), 1)
        self.assertEqual(journal.type, "sale")
        self.assertEqual(self.gifts.self_invoice_journal_id, journal)
        if "l10n_ro_sequence_type" in journal._fields:
            self.assertEqual(journal.l10n_ro_sequence_type, "autoinv1")
        if "l10n_ro_partner_id" in journal._fields:
            self.assertEqual(journal.l10n_ro_partner_id, self.company.partner_id)
        lines = self._autof_decision_lines(journal)
        if lines is not None:
            self.assertEqual(len(lines), 1)
            self.assertEqual(lines.document_type, "autoinvoice")
            self.assertTrue(lines.prefix)
            self.assertEqual(lines.date_from.year, lines.date_to.year)

    def test_self_invoice_journal(self):
        """The setup gives a self-invoice journal of the company, with its
        numbering decision line; running it again adds nothing."""
        self._assert_autof(self._autof())
        self.company._l10n_ro_nondeductible_setup()
        self.company._l10n_ro_nondeductible_setup()
        self._assert_autof(self._autof())

    def _run_migration(self, version):
        path = Path(__file__).parents[1] / "migrations" / version / "end-migrate.py"
        spec = importlib.util.spec_from_file_location("nd_end_migrate", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, "19.0.2.0.3")
        self.env.invalidate_all()

    def test_self_invoice_journal_migration(self):
        """A journal created by 19.0.2.0.3 (plain invoice journal, no
        decision line) is fixed by the migration, once."""
        journal = self._autof()
        vals = {}
        if "l10n_ro_sequence_type" in journal._fields:
            vals["l10n_ro_sequence_type"] = "normal"
        if "l10n_ro_partner_id" in journal._fields:
            vals["l10n_ro_partner_id"] = False
        journal.write(vals)
        lines = self._autof_decision_lines(journal)
        if lines is not None:
            lines.unlink()
        for _run in range(2):
            self._run_migration("19.0.2.0.4")
            self._assert_autof(self._autof())

    # VAT on payment

    def _pay(self, bill, amount, date="2026-02-10"):
        """A bank entry paying ``amount`` of ``bill``, reconciled with it."""
        journal = self.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", self.company.id)], limit=1
        )
        payable = bill.line_ids.filtered(
            lambda ml: ml.account_id.account_type == "liability_payable"
        )
        payment = self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": journal.id,
                "date": date,
                "line_ids": [
                    Command.create(
                        {
                            "account_id": payable.account_id.id,
                            "partner_id": bill.commercial_partner_id.id,
                            "balance": amount,
                        }
                    ),
                    Command.create(
                        {
                            "account_id": journal.default_account_id.id,
                            "balance": -amount,
                        }
                    ),
                ],
            }
        )
        payment.action_post()
        (
            payable
            | payment.line_ids.filtered(lambda ml: ml.account_id == payable.account_id)
        ).reconcile()
        return payment

    def _nd_cash_basis_moves(self, bill):
        return bill.tax_cash_basis_created_move_ids.filtered(
            lambda m: m.journal_id == self.car.journal_id
        )

    def test_vat_on_payment_follows_the_payments(self):
        """VAT on payment: the bill books no non deductible VAT; each payment
        moves the non deductible percent of the VAT it makes deductible from
        row 24 to row 24.2, on the date of the payment."""
        self.company.tax_exigibility = True
        tvaid_21 = self.company._l10n_ro_nd_ref("tvaid_21")
        self.assertEqual(tvaid_21.tax_exigibility, "on_payment")
        bill = self._bill(self.car, tax=tvaid_21)
        adjustment = bill.nondeductible_move_ids
        self.assertAlmostEqual(self._balance(adjustment, self.vat_4426), 0)
        self.assertAlmostEqual(self._balance(adjustment, self.vat_6352), 0)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24), 0)
        self.assertAlmostEqual(self._tag_balance(adjustment, self.tag_24_2), 0)
        self.assertFalse(self._nd_cash_basis_moves(bill))

        # Half of the bill paid: half of the VAT (105), half of it (52.50)
        # non deductible.
        self._pay(bill, 605)
        nd_moves = self._nd_cash_basis_moves(bill)
        self.assertEqual(len(nd_moves), 1)
        self.assertEqual(str(nd_moves.date), "2026-02-10")
        self.assertEqual(nd_moves.state, "posted")
        self.assertAlmostEqual(self._balance(nd_moves, self.vat_4426), -52.5)
        self.assertAlmostEqual(self._balance(nd_moves, self.vat_6352), 52.5)
        self.assertAlmostEqual(self._tag_balance(nd_moves, self.tag_24), -52.5)
        self.assertAlmostEqual(self._tag_balance(nd_moves, self.tag_24_2), 52.5)
        # The profit tax: the expense at the date of the bill, the non
        # deductible VAT at the date of the payment (50% of each).
        self.assertAlmostEqual(bill.invoice_line_ids.nondeductible_amount, 500)
        self.assertAlmostEqual(
            sum(nd_moves.line_ids.mapped("nondeductible_amount")), 26.25
        )
        report = self.env["account.nondeductible.situation"].get_nondeductible_expenses
        self.assertAlmostEqual(
            report(self.company, "2026-01-01", "2026-01-31").get(self.car, 0), 500
        )
        self.assertAlmostEqual(
            report(self.company, "2026-02-01", "2026-02-28").get(self.car, 0), 26.25
        )

        # The rest paid: 105 non deductible in all, 105 deducted.
        self._pay(bill, 605, date="2026-03-10")
        nd_moves = self._nd_cash_basis_moves(bill)
        self.assertEqual(len(nd_moves), 2)
        self.assertAlmostEqual(self._balance(nd_moves, self.vat_6352), 105)
        caba = bill.tax_cash_basis_created_move_ids - nd_moves
        all_moves = caba | nd_moves | adjustment
        self.assertAlmostEqual(self._tag_balance(all_moves, self.tag_24), 105)
        self.assertAlmostEqual(self._tag_balance(all_moves, self.tag_24_2), 105)

    def test_vat_on_payment_unreconciled(self):
        """Unreconciling the payment reverses its non deductible VAT with
        its cash basis entry."""
        self.company.tax_exigibility = True
        bill = self._bill(self.car, tax=self.company._l10n_ro_nd_ref("tvaid_21"))
        payment = self._pay(bill, 605)
        nd_move = self._nd_cash_basis_moves(bill)
        self.assertTrue(nd_move)
        payment.line_ids.remove_move_reconcile()
        # The partial is gone: the entry is no longer linked to the bill
        # through it, it is kept with its reversal.
        nd_moves = nd_move | nd_move.reversal_move_ids | self._nd_cash_basis_moves(bill)
        self.assertTrue(nd_move.reversal_move_ids)
        self.assertAlmostEqual(self._balance(nd_moves, self.vat_6352), 0)
        self.assertAlmostEqual(self._tag_balance(nd_moves, self.tag_24_2), 0)
        self.assertAlmostEqual(sum(nd_moves.line_ids.mapped("nondeductible_amount")), 0)

    def test_nondeductible_tax_on_payment(self):
        """A supplier with VAT on payment and a 50% non deductible tax: the
        VAT on payment position gives its on payment variant; the bill puts
        the whole VAT on the transition account, each payment moves its
        share to 4426 (deductible half) and 6352 (non deductible half)."""
        self.company.tax_exigibility = True
        tvaid_21 = self.company._l10n_ro_nd_ref("tvaid_21")
        tax = self.company._l10n_ro_nd_ref("tva_ic_ned_21_50")
        self.assertTrue(tax)
        self.assertEqual(tax.tax_exigibility, "on_payment")
        self.assertEqual(
            tax.cash_basis_transition_account_id,
            tvaid_21.cash_basis_transition_account_id,
        )
        position = tvaid_21.fiscal_position_ids[:1]
        self.assertTrue(position)
        self.assertEqual(position.map_tax(self.tva_ned_21_50), tax)
        self.assertEqual(position.map_tax(self.tvad_21), tvaid_21)
        # Idempotent.
        self.company._l10n_ro_nondeductible_setup()
        self.assertEqual(self.company._l10n_ro_nd_ref("tva_ic_ned_21_50"), tax)
        self.assertEqual(position.map_tax(self.tva_ned_21_50), tax)

        bill = self._bill(self.env["account.nondeductible.situation"], tax=tax)
        transition = tax.cash_basis_transition_account_id
        self.assertAlmostEqual(self._balance(bill, transition), 210)
        self.assertAlmostEqual(self._balance(bill, self.vat_4426), 0)
        self.assertAlmostEqual(self._balance(bill, self.vat_6352), 0)
        self._pay(bill, 605)
        caba = bill.tax_cash_basis_created_move_ids
        self.assertAlmostEqual(self._balance(caba, self.vat_4426), 52.5)
        self.assertAlmostEqual(self._balance(caba, self.vat_6352), 52.5)
        self.assertAlmostEqual(self._balance(caba, transition), -105)

    def test_on_payment_tax_from_invalid_source(self):
        """A migrated non deductible tax whose repartition a new tax would
        not pass gets no VAT on payment variant, and the setup goes on."""
        source = self.company._l10n_ro_nd_ref("tva_ned_5_50")
        self.assertTrue(source)
        existing = self.company._l10n_ro_nd_ref("tva_ic_ned_5_50")
        if existing:
            self.env["ir.model.data"].search(
                [("model", "=", "account.tax"), ("res_id", "=", existing.id)]
            ).unlink()
        # Tax factors of 160%: refused on a new tax.
        self.env.cr.execute(
            """
            UPDATE account_tax_repartition_line
               SET factor_percent = 80
             WHERE tax_id = %s AND repartition_type = 'tax'
            """,
            [source.id],
        )
        source.invalidate_recordset()
        self.env["account.tax.repartition.line"].invalidate_model()
        self.assertFalse(self.company._l10n_ro_nd_on_payment_tax("5", 50))
        self.company._l10n_ro_nondeductible_setup()
        self.assertFalse(self.company._l10n_ro_nd_ref("tva_ic_ned_5_50"))
