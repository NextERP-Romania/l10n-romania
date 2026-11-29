# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from datetime import date

from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestAssetRO(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("ro")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.profile_model = cls.env["account.asset.profile"]
        profiles = cls.profile_model._l10n_ro_create_default_profiles(cls.company)
        cls.transport = profiles.filtered(
            lambda p: p.account_asset_id.code.startswith("2133")
        )

    def _car(self, rules=None, **vals):
        values = {
            "name": "Car",
            "profile_id": self.transport.id,
            "purchase_value": 120000,
            "date_start": date(2026, 1, 15),
            "method_number": 60,
        }
        values.update(vals)
        if rules is not None:
            values["l10n_ro_deductibility_ids"] = [(0, 0, r) for r in rules]
        car = self.env["account.asset"].create(values)
        car.compute_depreciation_board()
        return car

    def _lines(self, car):
        return car.depreciation_line_ids.filtered(
            lambda line: line.type == "depreciate"
        ).sorted("line_date")

    def test_default_profiles_and_journal(self):
        self.assertTrue(self.transport)
        self.assertEqual(self.transport.journal_id.code, "AMORT")
        self.assertEqual(self.transport.method_period, "month")
        self.assertTrue(
            self.transport.account_expense_depreciation_id.code.startswith("6811")
        )
        # Idempotent
        again = self.profile_model._l10n_ro_create_default_profiles(self.company)
        self.assertFalse(again)

    def test_depreciation_starts_next_month(self):
        """Put in use on 15 January: the first depreciation is February."""
        lines = self._lines(self._car([]))
        self.assertEqual(lines[0].line_date.month, 2)
        self.assertAlmostEqual(lines[0].amount, 2000)

    def test_deductibility_cap_and_share(self):
        """Car with mixed use, 2,000 a month: deductible 50% of at most
        1,500 = 750, non-deductible 1,250."""
        car = self._car(
            [
                {
                    "date_from": date(2026, 1, 1),
                    "monthly_cap": 1500,
                    "deductible_percent": 50,
                }
            ]
        )
        self.assertAlmostEqual(self._lines(car)[0].l10n_ro_nondeductible_amount, 1250)

    def test_deductibility_from_profile(self):
        self.transport.write(
            {"l10n_ro_deductible_monthly_cap": 1500, "l10n_ro_deductible_percent": 50}
        )
        car = self._car()
        self.assertEqual(car.l10n_ro_deductibility_ids.monthly_cap, 1500)
        self.assertEqual(car.l10n_ro_deductibility_ids.date_from, date(2026, 1, 15))
        self.assertAlmostEqual(self._lines(car)[0].l10n_ro_nondeductible_amount, 1250)

    def test_deductibility_change_during_depreciation(self):
        """Used only for the business from April: the posted months keep
        1,250, the next ones only the cap applies (500)."""
        car = self._car(
            [
                {
                    "date_from": date(2026, 1, 1),
                    "monthly_cap": 1500,
                    "deductible_percent": 50,
                }
            ]
        )
        car.validate()
        feb, mar, apr = self._lines(car)[:3]
        (feb | mar).create_move()
        car.l10n_ro_deductibility_ids = [
            (
                0,
                0,
                {
                    "date_from": date(2026, 4, 1),
                    "monthly_cap": 1500,
                    "deductible_percent": 100,
                    "note": "Used only for the business",
                },
            )
        ]
        self.assertAlmostEqual(feb.l10n_ro_nondeductible_amount, 1250)
        self.assertAlmostEqual(mar.l10n_ro_nondeductible_amount, 1250)
        self.assertAlmostEqual(apr.l10n_ro_nondeductible_amount, 500)

    def test_saft_class_from_profile(self):
        self.assertEqual(self.transport.l10n_ro_saft_class, "2.3")
        car = self._car([])
        self.assertEqual(car.l10n_ro_saft_class, "2.3")

    def test_removal_romanian_residual_value(self):
        """Disposal after two months: 281x = 21x for the depreciation and
        6583 = 21x for the value not depreciated."""
        car = self._car([])
        car.validate()
        feb, mar = self._lines(car)[:2]
        (feb | mar).create_move()
        wizard = (
            self.env["account.asset.remove"]
            .with_context(active_id=car.id, active_ids=car.ids)
            .create({"date_remove": date(2026, 3, 31)})
        )
        self.assertEqual(wizard.posting_regime, "residual_value")
        action = wizard.remove()
        move = self.env["account.move"].search(action["domain"])
        balances = {line.account_id.code[:4]: line.balance for line in move.line_ids}
        self.assertAlmostEqual(balances["2813"], 4000)
        self.assertAlmostEqual(balances["6583"], 116000)
        self.assertAlmostEqual(balances["2133"], -120000)

    def test_fixed_assets_statement(self):
        car = self._car(
            [
                {
                    "date_from": date(2026, 1, 1),
                    "monthly_cap": 1500,
                    "deductible_percent": 50,
                }
            ]
        )
        car.validate()
        self._lines(car)[:2].create_move()
        wizard = self.env["l10n.ro.asset.report.wizard"].create(
            {"date_from": date(2026, 1, 1), "date_to": date(2026, 12, 31)}
        )
        row = next(r for r in wizard._rows() if r["asset"] == car)
        self.assertAlmostEqual(row["gross_begin"], 0)
        self.assertAlmostEqual(row["additions"], 120000)
        self.assertAlmostEqual(row["gross_end"], 120000)
        self.assertAlmostEqual(row["depreciation_period"], 4000)
        self.assertAlmostEqual(row["depreciation_end"], 4000)
        self.assertAlmostEqual(row["net_end"], 116000)
        self.assertAlmostEqual(row["nondeductible_period"], 2500)
        content, _type = self.env["ir.actions.report"]._render_qweb_html(
            "l10n_ro_account_asset_oca.action_report_l10n_ro_asset", wizard.ids
        )
        self.assertIn(b"Fixed Assets Statement", content)
