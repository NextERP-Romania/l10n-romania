# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from odoo.addons.l10n_ro_stock_account.tests.common import TestROStockCommon


class ROPriceDifferenceCommon(TestROStockCommon):
    """Finished product at standard price 80, made of 2 x component at 20
    and one hour of a work center at 10 + 50 per hour: actual cost 100."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.diff_account = cls.env["account.chart.template"].ref("pcg_3482")
        cls.category_std = cls.category_marfa_fifo.copy(
            {"name": "Finished at standard", "property_cost_method": "standard"}
        )
        cls.valuation = cls.category_std.property_stock_valuation_account_id
        cls.workcenter = cls.env["mrp.workcenter"].create(
            {
                "name": "Assembly",
                "l10n_ro_operating_cost_hour": 10,
                "l10n_ro_overhead_cost_hour": 50,
            }
        )
        cls.finished = cls.env["product.product"].create(
            {
                "name": "Finished",
                "is_storable": True,
                "categ_id": cls.category_std.id,
                "standard_price": 80,
            }
        )
        cls.bom = cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.finished.product_tmpl_id.id,
                "product_qty": 1,
                "bom_line_ids": [
                    (0, 0, {"product_id": cls.product_fifo.id, "product_qty": 2})
                ],
                "operation_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Assemble",
                            "workcenter_id": cls.workcenter.id,
                            "time_mode": "manual",
                            "time_cycle_manual": 60,
                        },
                    )
                ],
            }
        )
        cls.product_fifo.standard_price = 20
        cls._valued_stock(cls.location, 100)

    @classmethod
    def _valued_stock(cls, location, qty):
        """Opening stock of the component, valued at 20 in the location
        (FIFO per location)."""
        cls.env["stock.quant"].with_context(inventory_mode=True).create(
            {
                "product_id": cls.product_fifo.id,
                "location_id": location.id,
                "inventory_quantity": qty,
            }
        ).action_apply_inventory()

    def _new_mo(self, qty):
        mo = self.env["mrp.production"].create(
            {"product_id": self.finished.id, "bom_id": self.bom.id, "product_qty": qty}
        )
        mo.action_confirm()
        mo.qty_producing = qty
        mo._set_qty_producing()
        mo.workorder_ids.duration = 60 * qty
        mo.move_raw_ids.picked = True
        return mo

    def _produce(self, qty=1):
        mo = self._new_mo(qty)
        mo.button_mark_done()
        self.assertEqual(mo.state, "done")
        return mo

    def _balance(self, account, move_type=None):
        domain = [
            ("account_id", "=", account.id),
            ("product_id", "=", self.finished.id),
            ("parent_state", "=", "posted"),
        ]
        if move_type:
            domain.append(("move_id.l10n_ro_price_difference_type", "=", move_type))
        return sum(self.env["account.move.line"].search(domain).mapped("balance"))


@tagged("post_install", "-at_install")
class TestROPriceDifference(ROPriceDifferenceCommon):
    def test_production_difference(self):
        self._produce()
        self.assertEqual(self._balance(self.valuation), 80)
        self.assertEqual(self._balance(self.diff_account, "production"), 20)

    def test_production_difference_favourable(self):
        self.finished.standard_price = 120
        self._produce()
        self.assertEqual(self._balance(self.diff_account, "production"), -20)

    def test_standard_price_revaluation(self):
        self._produce()
        self.finished.standard_price = 150
        # The stock account follows the new standard price, the actual cost
        # (stock + differences) stays 100.
        self.assertEqual(self._balance(self.valuation), 150)
        self.assertEqual(self.finished.total_value, 150)
        self.assertEqual(self._balance(self.diff_account), -50)

    def _deliver(self, qty):
        move = self.env["stock.move"].create(
            {
                "product_id": self.finished.id,
                "product_uom_qty": qty,
                "location_id": self.location.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
            }
        )
        move._action_confirm()
        move._action_assign()
        move.picked = True
        move._action_done()

    def test_monthly_allocation(self):
        # 2 pieces: standard 160, actual 200, difference 40, K = 25%.
        self._produce(2)
        self._deliver(1)
        today = fields.Date.today()
        wizard = Form(self.env["l10n.ro.price.difference.allocation"])
        wizard.date_from = today.replace(day=1)
        wizard.date_to = today
        wizard.category_ids.clear()
        wizard.category_ids.add(self.category_std)
        wizard = wizard.save()
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertAlmostEqual(wizard.line_ids.coefficient, 25)
        self.assertEqual(wizard.line_ids.outflow_value, 80)
        self.assertEqual(wizard.line_ids.amount, 20)
        wizard.action_confirm()
        self.assertEqual(self._balance(self.diff_account), 20)
        with self.assertRaises(UserError):
            wizard.action_confirm()

    def test_wip(self):
        mo = self._new_mo(1)
        mo.workorder_ids.duration = 30
        wizard = Form(
            self.env["mrp.account.wip.accounting"].with_context(active_ids=mo.ids)
        ).save()
        by_account = {}
        for line in wizard.line_ids:
            by_account[line.account_id.code] = (
                by_account.get(line.account_id.code, 0) + line.debit - line.credit
            )
        expense = self.product_fifo.product_tmpl_id.get_product_accounts()["expense"]
        # 601 = 301 for the components, 331 = 711 for components + 30 min.
        self.assertEqual(by_account[expense.code], 40)
        self.assertEqual(by_account[self.valuation.code], -40)
        self.assertEqual(by_account["331000"], 70)
        self.assertEqual(by_account["711000"], -70)
        wizard.confirm()
