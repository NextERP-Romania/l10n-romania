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

    def _car(self, **vals):
        values = {
            "name": "Car",
            "profile_id": self.transport.id,
            "purchase_value": 120000,
            "date_start": date(2026, 1, 15),
            "method_number": 60,
        }
        values.update(vals)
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
        lines = self._lines(self._car())
        self.assertEqual(lines[0].line_date.month, 2)
        self.assertAlmostEqual(lines[0].amount, 2000)

    def test_asset_category_catalogue(self):
        category_obj = self.env["l10n.ro.asset.category"]
        self.assertGreater(category_obj.search_count([]), 500)
        car = category_obj.search([("code", "=", "2.3.2.1.1")])
        self.assertEqual((car.depreciation_min, car.depreciation_max), (4, 6))
        self.assertEqual(
            category_obj.search([("code", "=", "2.1.6.1.1.b")]).depreciation_max, 10
        )

    def test_asset_category_translation(self):
        self.env["res.lang"]._activate_lang("ro_RO")
        self.env["ir.module.module"]._load_module_terms(
            ["l10n_ro_account_asset_management"], ["ro_RO"], overwrite=True
        )
        category = self.env.ref(
            "l10n_ro_account_asset_management.asset_category_2_3_2_1_1"
        ).with_context(lang="ro_RO")
        self.assertEqual(category.name, "- autoturisme, în afară de:")

    def test_asset_category_from_profile(self):
        category = self.transport.l10n_ro_asset_category_id
        self.assertEqual(category.code, "2.3")
        self.assertEqual(category.display_name, "2.3 Means of transport")
        car = self._car()
        self.assertEqual(car.l10n_ro_asset_category_id, category)

    def test_removal_romanian_residual_value(self):
        """Disposal after two months: 281x = 21x for the depreciation and
        6583 = 21x for the value not depreciated."""
        car = self._car()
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
        car = self._car()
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
        content, _type = self.env["ir.actions.report"]._render_qweb_html(
            "l10n_ro_account_asset_management.action_report_l10n_ro_asset", wizard.ids
        )
        self.assertIn(b"Fixed Assets Statement", content)
