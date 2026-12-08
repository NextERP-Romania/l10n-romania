# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestROWorkcenterCost(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.workcenter = cls.env["mrp.workcenter"].create(
            {
                "name": "Cutting",
                "l10n_ro_operating_cost_hour": 30,
                "l10n_ro_overhead_cost_hour": 50,
            }
        )
        cls.component = cls.env["product.product"].create(
            {"name": "Fabric", "is_storable": True}
        )
        cls.finished = cls.env["product.product"].create(
            {"name": "Shirt", "is_storable": True}
        )
        cls.bom = cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.finished.product_tmpl_id.id,
                "product_qty": 1,
                "bom_line_ids": [
                    (0, 0, {"product_id": cls.component.id, "product_qty": 1})
                ],
                "operation_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Cut",
                            "workcenter_id": cls.workcenter.id,
                            "time_mode": "manual",
                            "time_cycle_manual": 60,
                        },
                    )
                ],
            }
        )

    def _produce(self):
        mo = self.env["mrp.production"].create(
            {"product_id": self.finished.id, "bom_id": self.bom.id, "product_qty": 1}
        )
        mo.action_confirm()
        mo.qty_producing = 1
        mo._set_qty_producing()
        mo.workorder_ids.duration = 120
        mo.move_raw_ids.picked = True
        mo.button_mark_done()
        self.assertEqual(mo.state, "done")
        return mo.workorder_ids

    def test_costs_hour_is_operating_plus_overhead(self):
        self.assertEqual(self.workcenter.costs_hour, 80)
        self.workcenter.l10n_ro_overhead_cost_hour = 70
        self.assertEqual(self.workcenter.costs_hour, 100)

    def test_finished_workorder_keeps_overhead_rate(self):
        workorder = self._produce()
        self.assertEqual(workorder.costs_hour, 80)
        self.assertEqual(workorder.l10n_ro_overhead_cost_hour, 50)
        self.assertEqual(workorder.l10n_ro_overhead_cost, 100)

        # A new overhead rate applies only to work orders finished later.
        self.workcenter.l10n_ro_overhead_cost_hour = 70
        self.assertEqual(workorder.costs_hour, 80)
        self.assertEqual(workorder.l10n_ro_overhead_cost, 100)

        new_workorder = self._produce()
        self.assertEqual(new_workorder.costs_hour, 100)
        self.assertEqual(new_workorder.l10n_ro_overhead_cost, 140)
