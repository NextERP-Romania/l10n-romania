# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests import Form, tagged

from .test_price_difference import ROPriceDifferenceCommon


@tagged("post_install", "-at_install")
class TestROWipWarehouse(ROPriceDifferenceCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.location.warehouse_id
        cls.warehouse2 = cls.location1.warehouse_id
        cls.diff_account2 = cls.diff_account.copy({"code": "348201"})
        cls.warehouse2.l10n_ro_price_difference_account_id = cls.diff_account2
        cls._valued_stock(cls.location1, 100)
        cls.wip_account, cls.production_account = (
            cls.env.company._l10n_ro_wip_accounts()
        )
        cls.productive = cls.env["mrp.workcenter.productivity.loss"].search(
            [("loss_type", "=", "productive")], limit=1
        )

    def _balance_wh(self, account, warehouse):
        lines = self.env["account.move.line"].search(
            [
                ("account_id", "=", account.id),
                ("product_id", "=", self.finished.id),
                ("parent_state", "=", "posted"),
                ("l10n_ro_warehouse_id", "=", warehouse.id),
            ]
        )
        return sum(lines.mapped("balance"))

    def _new_mo_wh(self, qty, warehouse):
        mo = self.env["mrp.production"].create(
            {
                "product_id": self.finished.id,
                "bom_id": self.bom.id,
                "product_qty": qty,
                "picking_type_id": warehouse.manu_type_id.id,
            }
        )
        mo.action_confirm()
        return mo

    # ------------------------------------------------------------------
    # 348 per warehouse
    # ------------------------------------------------------------------

    def test_difference_per_warehouse(self):
        self._produce()  # warehouse 1: actual 100, standard 80
        mo = self._new_mo_wh(1, self.warehouse2)
        mo.qty_producing = 1
        mo._set_qty_producing()
        mo.workorder_ids.duration = 120  # more time: actual 160
        mo.move_raw_ids.picked = True
        mo.button_mark_done()
        # components valued at 20 in warehouse 2 as well: actual 40 + 120
        self.assertEqual(sum(mo.move_raw_ids.mapped("value")), 40)
        self.assertEqual(self._balance_wh(self.diff_account, self.warehouse), 20)
        self.assertEqual(self._balance_wh(self.diff_account2, self.warehouse2), 80)

        # The revaluation follows the stock of each warehouse.
        self.finished.standard_price = 90
        self.assertEqual(self._balance_wh(self.diff_account, self.warehouse), 10)
        self.assertEqual(self._balance_wh(self.diff_account2, self.warehouse2), 70)

        # One coefficient per warehouse: only warehouse 2 sells.
        self._deliver_from(self.location1, 1)
        today = fields.Date.today()
        wizard = Form(self.env["l10n.ro.price.difference.allocation"])
        wizard.date_from = today.replace(day=1)
        wizard.date_to = today
        wizard.category_ids.clear()
        wizard.category_ids.add(self.category_std)
        wizard = wizard.save()
        self.assertEqual(wizard.line_ids.warehouse_id, self.warehouse2)
        self.assertAlmostEqual(wizard.line_ids.coefficient, 70 / 90 * 100, places=4)
        self.assertEqual(wizard.line_ids.amount, 70)
        wizard.action_confirm()
        self.assertEqual(self._balance_wh(self.diff_account2, self.warehouse2), 0)
        self.assertEqual(self._balance_wh(self.diff_account, self.warehouse), 10)

    def _deliver_from(self, location, qty):
        move = self.env["stock.move"].create(
            {
                "product_id": self.finished.id,
                "product_uom_qty": qty,
                "location_id": location.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
            }
        )
        move._action_confirm()
        move._action_assign()
        move.picked = True
        move._action_done()

    # ------------------------------------------------------------------
    # 331
    # ------------------------------------------------------------------

    def _consume_early(self, mo):
        mo.move_raw_ids.quantity = 2
        mo.move_raw_ids.picked = True
        mo.move_raw_ids.with_context(skip_mo_check=True)._action_done()

    def _record_time(self, mo, minutes, end):
        return self.env["mrp.workcenter.productivity"].create(
            {
                "workcenter_id": self.workcenter.id,
                "workorder_id": mo.workorder_ids.id,
                "loss_id": self.productive.id,
                "date_start": end - relativedelta(minutes=minutes),
                "date_end": end,
            }
        )

    def _wip(self, mo):
        lines = mo.l10n_ro_wip_move_ids.line_ids.filtered(
            lambda line: line.account_id == self.wip_account
        )
        return lines

    def _close(self, mo):
        mo.qty_producing = 1
        mo._set_qty_producing()
        mo.button_mark_done()
        self.assertEqual(mo.state, "done")

    def test_wip_always(self):
        self.env.company.l10n_ro_wip_mode = "always"
        mo = self._new_mo_wh(1, self.warehouse)
        self._consume_early(mo)
        self.assertEqual(sum(self._wip(mo).mapped("balance")), 40)
        self._record_time(mo, 30, fields.Datetime.now())
        self.assertEqual(sum(self._wip(mo).mapped("balance")), 70)
        self._close(mo)
        # the early consumption is in the actual cost: 40 + 30 = 70 < 80
        self.assertEqual(self._balance_wh(self.diff_account, self.warehouse), -10)
        # reversed by the finished product
        self.assertEqual(sum(self._wip(mo).mapped("balance")), 0)
        self.assertTrue(
            mo.l10n_ro_wip_move_ids.filtered(
                lambda m: m.l10n_ro_price_difference_type == "wip_reversal"
            )
        )

    def test_wip_cross_month(self):
        self.env.company.l10n_ro_wip_mode = "cross_month"
        mo = self._new_mo_wh(1, self.warehouse)
        last_month = fields.Datetime.now() - relativedelta(months=1)
        self._record_time(mo, 30, last_month)
        self._consume_early(mo)
        # the time of last month alone is not booked; the material taken out
        # this month makes two months: both are booked at their own dates
        self.assertTrue(mo.l10n_ro_wip_active)
        dates = sorted(self._wip(mo).mapped("date"))
        self.assertEqual(dates, [last_month.date(), fields.Date.today()])
        self.assertEqual(sum(self._wip(mo).mapped("balance")), 70)
        # from now on, every time is booked
        self._record_time(mo, 60, fields.Datetime.now())
        self.assertEqual(sum(self._wip(mo).mapped("balance")), 130)
        self._close(mo)
        self.assertEqual(sum(self._wip(mo).mapped("balance")), 0)

    def test_wip_cross_month_same_month(self):
        self.env.company.l10n_ro_wip_mode = "cross_month"
        mo = self._new_mo_wh(1, self.warehouse)
        self._record_time(mo, 30, fields.Datetime.now())
        self._consume_early(mo)
        self.assertFalse(mo.l10n_ro_wip_active)
        self.assertFalse(mo.l10n_ro_wip_move_ids)

    def test_wip_cross_month_cron(self):
        self.env.company.l10n_ro_wip_mode = "cross_month"
        mo = self._new_mo_wh(1, self.warehouse)
        self._record_time(mo, 30, fields.Datetime.now() - relativedelta(months=1))
        self.assertFalse(mo.l10n_ro_wip_active)
        self.env["res.company"]._l10n_ro_cron_wip_cross_month()
        self.assertTrue(mo.l10n_ro_wip_active)
        self.assertEqual(sum(self._wip(mo).mapped("balance")), 30)

    def test_settings_warning_time_only(self):
        early = self.env["ir.module.module"].search(
            [("name", "=", "mrp_consumption_time"), ("state", "=", "installed")]
        )
        settings = self.env["res.config.settings"].create(
            {"l10n_ro_wip_mode": "always"}
        )
        self.assertEqual(settings.l10n_ro_wip_time_only, not early)
        settings.l10n_ro_wip_mode = "wizard"
        self.assertFalse(settings.l10n_ro_wip_time_only)
