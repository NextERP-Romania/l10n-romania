# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests import tagged

from .test_price_difference import ROPriceDifferenceCommon


@tagged("post_install", "-at_install")
class TestROCategoryOverhead(ROPriceDifferenceCommon):
    """Components 2 x 20 plus one hour of the work center at 60: a base of
    100, and a production overhead of 10% on the category gives 110."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.category_std.l10n_ro_overhead_percent = 10

    def test_standard_price_difference_includes_overhead(self):
        mo = self._produce()
        self.assertEqual(mo.l10n_ro_overhead_cost, 10)
        self.assertEqual(self._balance(self.valuation), 80)
        # actual cost 110 against the standard value 80
        self.assertEqual(self._balance(self.diff_account, "production"), 30)

    def test_fifo_finished_value_includes_overhead(self):
        category_fifo = self.category_std.copy(
            {"name": "Finished FIFO", "property_cost_method": "fifo"}
        )
        self.finished.categ_id = category_fifo
        mo = self._produce(2)
        self.assertEqual(mo.l10n_ro_overhead_cost, 20)
        finished = mo.move_finished_ids.filtered(
            lambda m: m.product_id == self.finished
        )
        self.assertEqual(finished.value, 220)
        self.assertEqual(self.finished.total_value, 220)

    def test_no_overhead_without_percent(self):
        self.category_std.l10n_ro_overhead_percent = 0
        mo = self._produce()
        self.assertEqual(mo.l10n_ro_overhead_cost, 0)
        self.assertEqual(self._balance(self.diff_account, "production"), 20)

    def test_bom_price_includes_overhead(self):
        self.finished.button_bom_cost()
        self.assertAlmostEqual(self.finished.standard_price, 110)
