# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

"""Internal transfers with FIFO per location.

Every location keeps its own stack: a transfer - a relocation included -
takes the oldest layers off the source like a delivery does, valued at what
they cost, and puts them on the destination as a new entry dated as the
transfer.
"""

from odoo.tests import tagged

from .common import TestROStockCommon


@tagged("post_install", "-at_install")
class TestFifoTransferLayers(TestROStockCommon):
    @classmethod
    @TestROStockCommon.setup_country("ro")
    def setUpClass(cls):
        super().setUpClass()
        cls.customer_location = cls.env.ref("stock.stock_location_customers")

    def _move(self, src, dest, qty):
        move = self.env["stock.move"].create(
            {
                "product_id": self.product_fifo.id,
                "product_uom_qty": qty,
                "product_uom": self.product_fifo.uom_id.id,
                "location_id": src.id,
                "location_dest_id": dest.id,
            }
        )
        move._action_confirm()
        move._action_assign()
        # Reservation may pick the goods in a sublocation; take them from
        # the source itself.
        move.move_line_ids.unlink()
        self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": self.product_fifo.id,
                "product_uom_id": self.product_fifo.uom_id.id,
                "location_id": src.id,
                "location_dest_id": dest.id,
                "quantity": qty,
                "picked": True,
            }
        )
        move.picked = True
        move._action_done()
        return self.env["stock.move"].search(
            [
                ("product_id", "=", self.product_fifo.id),
                ("location_id", "=", src.id),
                ("location_dest_id", "=", dest.id),
                ("state", "=", "done"),
                ("id", ">=", move.id),
            ]
        )

    def _remaining(self, moves):
        moves.invalidate_recordset(["remaining_qty", "remaining_value"])
        return sum(moves.mapped("remaining_qty")), sum(moves.mapped("remaining_value"))

    def test_transfer_takes_layers_and_feeds_destination(self):
        """100 then 120 in stock; 3 moved to a sublocation take 2 x 100 and
        1 x 120, and a delivery from there takes the oldest of those."""
        receipt_a = self._receive(2, 100.0, 1)
        receipt_b = self._receive(2, 120.0, 2)
        transfer = self._move(self.location, self.location_sub_1, 3)
        self.assertAlmostEqual(sum(transfer.mapped("value")), 320.0, places=2)
        self.assertEqual(self._remaining(receipt_a), (0.0, 0.0))
        self.assertEqual(self._remaining(receipt_b), (1.0, 120.0))
        self.assertEqual(self._remaining(transfer), (3.0, 320.0))

        delivery = self._move(self.location_sub_1, self.customer_location, 2)
        self.assertAlmostEqual(sum(delivery.mapped("value")), 200.0, places=2)
        self.assertEqual(self._remaining(transfer), (1.0, 120.0))
        # The stock left in the parent location is untouched by the delivery.
        self.assertEqual(self._remaining(receipt_b), (1.0, 120.0))

    def test_transfer_is_dated_on_the_destination(self):
        """Layers reach the sublocation in the order they were moved there:
        the first one moved goes out first."""
        self._receive(1, 100.0, 1)
        first = self._move(self.location, self.location_sub_1, 1)
        self._receive(2, 150.0, 2)
        second = self._move(self.location, self.location_sub_1, 1)
        self.assertAlmostEqual(sum(first.mapped("value")), 100.0, places=2)
        self.assertAlmostEqual(sum(second.mapped("value")), 150.0, places=2)

        delivery = self._move(self.location_sub_1, self.customer_location, 1)
        self.assertAlmostEqual(sum(delivery.mapped("value")), 100.0, places=2)
        self.assertEqual(self._remaining(first), (0.0, 0.0))
        self.assertEqual(self._remaining(second), (1.0, 150.0))

    def test_relocation_is_valued(self):
        """Relocating quants is a transfer like any other: it carries the
        value of the layers it moves."""
        receipt = self._receive(2, 100.0, 1)
        quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product_fifo.id),
                ("location_id", "=", self.location.id),
            ]
        )
        quants.move_quants(location_dest_id=self.location_sub_2, message="reloc")
        relocation = self.env["stock.move"].search(
            [
                ("product_id", "=", self.product_fifo.id),
                ("location_id", "=", self.location.id),
                ("location_dest_id", "=", self.location_sub_2.id),
                ("state", "=", "done"),
            ]
        )
        self.assertAlmostEqual(sum(relocation.mapped("value")), 200.0, places=2)
        self.assertEqual(self._remaining(receipt), (0.0, 0.0))
        self.assertEqual(self._remaining(relocation), (2.0, 200.0))

        delivery = self._move(self.location_sub_2, self.customer_location, 1)
        self.assertAlmostEqual(sum(delivery.mapped("value")), 100.0, places=2)
