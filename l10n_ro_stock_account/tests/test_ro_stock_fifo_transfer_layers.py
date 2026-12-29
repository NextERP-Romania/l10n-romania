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
        # The goods leave the shelf of the layers they take: the moves are
        # found by where they go, not by where they were asked from.
        return self.env["stock.move"].search(
            [
                ("product_id", "=", self.product_fifo.id),
                ("location_dest_id", "=", dest.id),
                ("state", "=", "done"),
                ("id", ">=", move.id),
            ]
        )

    def _buy(self, location, qty, price):
        self.product_fifo.standard_price = price
        supplier = self.env.ref("stock.stock_location_suppliers")
        return self._move(supplier, location, qty)

    def _qty(self, location):
        quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product_fifo.id),
                ("location_id", "=", location.id),
            ]
        )
        return sum(quants.mapped("quantity"))

    def _assert_consistent(self, *locations):
        """On every location the quants are what came in minus what went
        out, by the moves and by their lines alike."""
        for location in locations:
            done = self.env["stock.move"].search(
                [("product_id", "=", self.product_fifo.id), ("state", "=", "done")]
            )
            moves_in = sum(
                done.filtered(lambda m, loc=location: m.location_dest_id == loc).mapped(
                    "quantity"
                )
            )
            moves_out = sum(
                done.filtered(lambda m, loc=location: m.location_id == loc).mapped(
                    "quantity"
                )
            )
            lines = done.move_line_ids
            lines_in = sum(
                lines.filtered(
                    lambda ml, loc=location: ml.location_dest_id == loc
                ).mapped("quantity")
            )
            lines_out = sum(
                lines.filtered(lambda ml, loc=location: ml.location_id == loc).mapped(
                    "quantity"
                )
            )
            qty = self._qty(location)
            self.assertAlmostEqual(moves_in - moves_out, qty, msg=location.name)
            self.assertAlmostEqual(lines_in - lines_out, qty, msg=location.name)

    def _stack(self, location):
        """What is left of each move in the stack of ``location``."""
        self.env.invalidate_all()
        stack = self.product_fifo._get_remaining_moves_ro(location=location)
        return {
            move: qty for move, qty in stack.get(self.product_fifo, {}).items() if qty
        }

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
        # On the shelf: the moves of the transfer.
        self.assertEqual(sum(self._stack(self.location_sub_1).values()), 3.0)
        self.assertEqual(set(self._stack(self.location_sub_1)), set(transfer))
        self.assertEqual(self._remaining(receipt_a), (0.0, 0.0))
        self.assertEqual(self._remaining(receipt_b), (1.0, 120.0))
        self.assertEqual(self._remaining(transfer), (3.0, 320.0))

        delivery = self._move(self.location_sub_1, self.customer_location, 2)
        self.assertAlmostEqual(sum(delivery.mapped("value")), 200.0, places=2)
        self.assertEqual(sum(self._stack(self.location_sub_1).values()), 1.0)
        # The stock left in Stock itself is untouched by the delivery.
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
        self.assertEqual(self._stack(self.location_sub_1), {second: 1.0})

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
        self.assertEqual(self._stack(self.location_sub_2), {relocation: 2.0})
        self.assertEqual(self._remaining(receipt), (0.0, 0.0))

        delivery = self._move(self.location_sub_2, self.customer_location, 1)
        self.assertAlmostEqual(sum(delivery.mapped("value")), 100.0, places=2)

    def test_transfer_dates_the_quant_as_the_layer(self):
        """The quant moved to a shelf is dated as the transfer, like its
        layer, so that the FIFO removal strategy reserves the shelves in the
        order of their layers."""
        self._receive(2, 100.0, 1)
        quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product_fifo.id),
                ("location_id", "=", self.location.id),
            ]
        )
        quant.in_date = "2020-01-01 00:00:00"
        self._move(self.location, self.location_sub_1, 2)
        moved = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product_fifo.id),
                ("location_id", "=", self.location_sub_1.id),
            ]
        )
        self.assertGreater(str(moved.in_date), "2020-01-01 00:00:00")

    def test_out_picked_on_several_shelves_is_cut_per_shelf(self):
        """Asked from Stock and picked on two shelves: one move per shelf,
        each with its lines and the layers of its own shelf."""
        supplier = self.env.ref("stock.stock_location_suppliers")
        self.product_fifo.standard_price = 80.0
        self._move(supplier, self.location_sub_1, 1)
        self.product_fifo.standard_price = 100.0
        self._move(supplier, self.location_sub_2, 1)

        move = self.env["stock.move"].create(
            {
                "product_id": self.product_fifo.id,
                "product_uom_qty": 2,
                "product_uom": self.product_fifo.uom_id.id,
                "location_id": self.location.id,
                "location_dest_id": self.customer_location.id,
            }
        )
        move._action_confirm()
        move.move_line_ids.unlink()
        for shelf in (self.location_sub_1, self.location_sub_2):
            self.env["stock.move.line"].create(
                {
                    "move_id": move.id,
                    "product_id": self.product_fifo.id,
                    "product_uom_id": self.product_fifo.uom_id.id,
                    "location_id": shelf.id,
                    "location_dest_id": self.customer_location.id,
                    "quantity": 1,
                    "picked": True,
                }
            )
        move.picked = True
        move._action_done()
        moves = self.env["stock.move"].search(
            [
                ("product_id", "=", self.product_fifo.id),
                ("location_dest_id", "=", self.customer_location.id),
                ("state", "=", "done"),
            ]
        )
        by_shelf = {m.location_id: m for m in moves}
        self.assertEqual(set(by_shelf), {self.location_sub_1, self.location_sub_2})
        for shelf, move in by_shelf.items():
            self.assertEqual(move.move_line_ids.location_id, shelf)
        self.assertAlmostEqual(by_shelf[self.location_sub_1].value, 80.0, places=2)
        self.assertAlmostEqual(by_shelf[self.location_sub_2].value, 100.0, places=2)

    def test_out_follows_the_oldest_layer_of_the_subtree(self):
        """Asked from Stock, whose oldest layer sits on a shelf below it: the
        delivery leaves that shelf, at that layer's value, and the move, its
        lines and the quants all say so."""
        self._buy(self.location_sub_1, 2, 80.0)
        self._buy(self.location, 2, 100.0)
        delivery = self._move(self.location, self.customer_location, 1)
        self.assertEqual(delivery.location_id, self.location_sub_1)
        self.assertEqual(delivery.move_line_ids.location_id, self.location_sub_1)
        self.assertAlmostEqual(delivery.value, 80.0, places=2)
        self.assertEqual(self._qty(self.location_sub_1), 1.0)
        self.assertEqual(self._qty(self.location), 2.0)
        self._assert_consistent(self.location, self.location_sub_1)

    def test_out_across_the_subtree_is_cut_per_layer(self):
        """Two units asked from Stock: one from the shelf's older layer, one
        from Stock's own."""
        self._buy(self.location_sub_1, 1, 80.0)
        self._buy(self.location, 2, 100.0)
        delivery = self._move(self.location, self.customer_location, 2)
        by_location = {m.location_id: m.value for m in delivery}
        self.assertEqual(by_location, {self.location_sub_1: 80.0, self.location: 100.0})
        self.assertEqual(self._qty(self.location_sub_1), 0.0)
        self.assertEqual(self._qty(self.location), 1.0)
        self._assert_consistent(self.location, self.location_sub_1)

    def test_out_of_a_shelf_never_takes_from_its_parent(self):
        """A shelf with nothing on it does not take Stock's layers: it goes
        negative, valued at the cost price."""
        self._buy(self.location, 2, 100.0)
        self.product_fifo.standard_price = 90.0
        delivery = self._move(self.location_sub_1, self.customer_location, 1)
        self.assertEqual(delivery.location_id, self.location_sub_1)
        self.assertAlmostEqual(delivery.value, 90.0, places=2)
        self.assertEqual(self._qty(self.location_sub_1), -1.0)
        self.assertEqual(self._qty(self.location), 2.0)
        self._assert_consistent(self.location, self.location_sub_1)

    def test_transfer_to_a_sibling_shelf_takes_the_oldest_layer(self):
        """Stock to shelf 2, the oldest layer being on shelf 1: the goods go
        from shelf 1 to shelf 2."""
        self._buy(self.location_sub_1, 1, 80.0)
        self._buy(self.location, 1, 100.0)
        transfer = self._move(self.location, self.location_sub_2, 1)
        self.assertEqual(transfer.location_id, self.location_sub_1)
        self.assertAlmostEqual(transfer.value, 80.0, places=2)
        self.assertEqual(self._stack(self.location_sub_2), {transfer: 1.0})
        self._assert_consistent(self.location, self.location_sub_1, self.location_sub_2)

    def test_transfer_into_a_shelf_leaves_that_shelf_out(self):
        """Stock to shelf 1, the oldest layer being on shelf 1 already: the
        transfer takes Stock's own layer, it does not move shelf 1 onto
        itself."""
        self._buy(self.location_sub_1, 1, 80.0)
        self._buy(self.location, 1, 100.0)
        transfer = self._move(self.location, self.location_sub_1, 1)
        self.assertEqual(transfer.location_id, self.location)
        self.assertAlmostEqual(transfer.value, 100.0, places=2)
        self.assertEqual(self._qty(self.location_sub_1), 2.0)
        self.assertEqual(self._qty(self.location), 0.0)
        self._assert_consistent(self.location, self.location_sub_1)

    def test_receipt_compensates_the_negative_shelves_below(self):
        """A shelf went negative; a receipt in Stock settles it at the
        receipt's price, and the rest stays a layer in Stock."""
        self.env.company.fifo_location_negative_compensation = True
        self.product_fifo.standard_price = 90.0
        delivery = self._move(self.location_sub_1, self.customer_location, 1)
        self.assertEqual(delivery.fifo_neg_pending_qty, 1.0)
        receipt = self._buy(self.location, 3, 120.0)
        self.assertEqual(delivery.fifo_neg_pending_qty, 0.0)
        self.assertAlmostEqual(delivery.value, 120.0, places=2)
        self.assertEqual(self._stack(self.location), {receipt: 3.0})
        self._assert_consistent(self.location, self.location_sub_1)
