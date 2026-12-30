# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests import tagged

from .common import TestROStockCommon


@tagged("post_install", "-at_install")
class TestInventoryPlusEntry(TestROStockCommon):
    def _apply_inventory(self, qty):
        self.env["stock.quant"].with_context(inventory_mode=True).create(
            {
                "product_id": self.product_fifo.id,
                "location_id": self.location.id,
                "inventory_quantity": qty,
            }
        ).action_apply_inventory()
        return self.env["stock.move"].search(
            [
                ("product_id", "=", self.product_fifo.id),
                ("is_inventory", "=", True),
                ("state", "=", "done"),
            ],
            order="id desc",
            limit=1,
        )

    def _valuation_line(self, move):
        stock_account = self.product_fifo.categ_id.property_stock_valuation_account_id
        return move.account_move_id.line_ids.filtered(
            lambda line: line.account_id == stock_account
        )

    def test_plus_inventory_debits_stock(self):
        """A surplus enters stock: 3xx debit / expense credit, both positive."""
        self._receive(5, 100, 0)
        move = self._apply_inventory(7)
        self.assertEqual(move.l10n_ro_move_type, "plus_inventory")
        entry = move.account_move_id
        self.assertTrue(entry)
        self.assertFalse(entry.is_storno)
        valuation = self._valuation_line(move)
        self.assertRecordValues(
            valuation, [{"debit": 200.0, "credit": 0.0, "is_storno": False}]
        )
        counterpart = entry.line_ids - valuation
        self.assertRecordValues(
            counterpart, [{"debit": 0.0, "credit": 200.0, "is_storno": False}]
        )

    def test_minus_inventory_credits_stock(self):
        """A shortage leaves stock: expense debit / 3xx credit."""
        self._receive(5, 100, 0)
        move = self._apply_inventory(3)
        self.assertEqual(move.l10n_ro_move_type, "minus_inventory")
        self.assertFalse(move.account_move_id.is_storno)
        self.assertRecordValues(
            self._valuation_line(move),
            [{"debit": 0.0, "credit": 200.0, "is_storno": False}],
        )
