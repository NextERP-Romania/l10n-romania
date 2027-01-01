# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from unittest.mock import patch


class FifoTotalValueCases:
    def _l10n_ro_move_now(self, src, dest, qty):
        move = self.env["stock.move"].create(
            {
                "product_id": self.product_fifo.id,
                "product_uom_qty": qty,
                "product_uom": self.product_fifo.uom_id.id,
                "location_id": src.id,
                "location_dest_id": dest.id,
                "company_id": self.env.company.id,
            }
        )
        move._action_confirm()
        move._action_assign()
        move.move_line_ids.write({"location_id": src.id})
        move.picked = True
        move._action_done()
        return move

    def test_fifo_product_total_value_per_location(self):
        """``product.total_value`` is the sum of the per-location FIFO
        values, the same as the quants' (#1765)."""
        customers = self.env.ref("stock.stock_location_customers")
        self._receive(10, 10, "tv_po1")
        self._l10n_ro_move_now(self.location, self.location_sub_1, 10)
        self._receive(10, 20, "tv_po2")
        self._l10n_ro_move_now(self.location, customers, 10)
        quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product_fifo.id),
                ("location_id.usage", "=", "internal"),
            ]
        )
        self.assertAlmostEqual(sum(quants.mapped("quantity")), 10.0)
        self.assertAlmostEqual(sum(quants.mapped("value")), 100.0)
        product = self.product_fifo.with_company(self.env.company)
        product.invalidate_recordset(["total_value"])
        self.assertAlmostEqual(product.total_value, 100.0)

    def _l10n_ro_stock_quants(self):
        return self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product_fifo.id),
                ("location_id.usage", "=", "internal"),
            ]
        )

    def _l10n_ro_one_pair_values(self, quants):
        """The value of each quant from its own stack walk, without the
        batch: no shared cache, so nothing comes from the batch walk."""
        return {
            quant.id: quant.product_id.with_company(quant.company_id)._run_fifo_value(
                quant.quantity, location=quant.location_id
            )
            for quant in quants
        }

    def _l10n_ro_layered_stock(self):
        """Three layers in the stock location, part of them moved to a
        sublocation and part delivered: the stacks of both locations start
        in the middle of a layer."""
        customers = self.env.ref("stock.stock_location_customers")
        self._receive(10, 10, "bv_po1")
        self._receive(10, 20, "bv_po2")
        self._receive(10, 30, "bv_po3")
        self._l10n_ro_move_now(self.location, self.location_sub_1, 15)
        self._l10n_ro_move_now(self.location, customers, 5)

    def test_fifo_quant_value_batch_matches_one_pair_walk(self):
        """The quants valued together, from the stacks walked in one batch,
        are worth what each quant's own stack walk gives."""
        self._l10n_ro_layered_stock()
        quants = self._l10n_ro_stock_quants()
        self.assertEqual(len(quants.location_id), 2)
        expected = self._l10n_ro_one_pair_values(quants)
        quants.invalidate_recordset(["value"])
        self.env["stock.move"].invalidate_model(["remaining_qty", "remaining_value"])
        for quant in quants:
            self.assertAlmostEqual(quant.value, expected[quant.id])
        value_by_location = {q.location_id: q.value for q in quants}
        # the transfer took 10 at 10 and 5 at 20, the delivery the other 5 at
        # 20: the stock location keeps the last layer
        self.assertAlmostEqual(value_by_location[self.location], 300.0)
        self.assertAlmostEqual(value_by_location[self.location_sub_1], 200.0)

    def test_fifo_quant_value_batch_deep_stack_falls_back(self):
        """A stack deeper than the moves the batch reads is left out of the
        cache, and the quant is valued by its own stack walk."""
        self._l10n_ro_layered_stock()
        quants = self._l10n_ro_stock_quants()
        expected = self._l10n_ro_one_pair_values(quants)
        Product = type(self.env["product.product"])
        with patch.object(Product, "_l10n_ro_fifo_prime_depth", 1):
            cache = {}
            self.env["product.product"].with_context(
                fifo_stack_cache=cache
            )._l10n_ro_prime_fifo_stacks(
                {(q.product_id.id, q.location_id.id) for q in quants}
            )
            # each location's stock came in with a single move
            self.assertIn((self.product_fifo.id, self.location.id, None, None), cache)
            quants.invalidate_recordset(["value"])
            self.env["stock.move"].invalidate_model(
                ["remaining_qty", "remaining_value"]
            )
            for quant in quants:
                self.assertAlmostEqual(quant.value, expected[quant.id])
        # the stock location's stock now comes from three receptions
        self._receive(5, 40, "bv_po4")
        self._receive(5, 50, "bv_po5")
        quants = self._l10n_ro_stock_quants()
        expected = self._l10n_ro_one_pair_values(quants)
        with patch.object(Product, "_l10n_ro_fifo_prime_depth", 1):
            cache = {}
            self.env["product.product"].with_context(
                fifo_stack_cache=cache
            )._l10n_ro_prime_fifo_stacks(
                {(q.product_id.id, q.location_id.id) for q in quants}
            )
            self.assertNotIn(
                (self.product_fifo.id, self.location.id, None, None), cache
            )
            quants.invalidate_recordset(["value"])
            self.env["stock.move"].invalidate_model(
                ["remaining_qty", "remaining_value"]
            )
            for quant in quants:
                self.assertAlmostEqual(quant.value, expected[quant.id])

    def _l10n_ro_moves_with_remaining(self):
        moves = self.env["stock.move"].search(
            [("product_id", "=", self.product_fifo.id), ("state", "=", "done")]
        )
        moves.invalidate_recordset(["remaining_qty"])
        return moves.filtered(lambda m: m.remaining_qty > 0)

    def test_fifo_remaining_search_matches_the_computed_quantity(self):
        """The Remaining filter returns the moves whose remaining quantity,
        read from their location's stack, is not zero: the last layer of the
        stock location and the transfer to the sublocation (split per layer
        it took)."""
        self._l10n_ro_layered_stock()
        expected = self._l10n_ro_moves_with_remaining()
        self.assertEqual(
            set(expected.location_dest_id), {self.location, self.location_sub_1}
        )
        self.assertAlmostEqual(sum(expected.mapped("remaining_qty")), 25.0)
        found = self.env["stock.move"].search(
            [("product_id", "=", self.product_fifo.id), ("remaining_qty", "=", True)]
        )
        self.assertEqual(found, expected)

    def test_fifo_remaining_search_keeps_archived_products(self):
        """An archived product still in stock keeps its moves in the
        Remaining filter."""
        self._l10n_ro_layered_stock()
        expected = self._l10n_ro_moves_with_remaining()
        self.product_fifo.active = False
        found = self.env["stock.move"].search(
            [("product_id", "=", self.product_fifo.id), ("remaining_qty", "=", True)]
        )
        self.assertEqual(found, expected)

    def _l10n_ro_lot_move(self, product, src, dest, qty, lot_name, price=None):
        """Move ``qty`` of one lot; a receipt without an order is valued at
        the product cost, set to ``price``."""
        if price is not None:
            product.standard_price = price
        vals = {
            "product_id": product.id,
            "product_uom_qty": qty,
            "product_uom": product.uom_id.id,
            "location_id": src.id,
            "location_dest_id": dest.id,
            "company_id": self.env.company.id,
        }
        move = self.env["stock.move"].create(vals)
        move._action_confirm()
        move._action_assign()
        lot = self.env["stock.lot"].search(
            [("product_id", "=", product.id), ("name", "=", lot_name)]
        ) or self.env["stock.lot"].create({"name": lot_name, "product_id": product.id})
        move.move_line_ids.unlink()
        self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": product.id,
                "product_uom_id": product.uom_id.id,
                "quantity": qty,
                "lot_id": lot.id,
                "location_id": src.id,
                "location_dest_id": dest.id,
            }
        )
        move.picked = True
        move._action_done()
        return move

    def test_fifo_quant_value_lots_share_the_location_stack(self):
        """Several lots of a product that is not valued per lot, in one
        location: the quants share the location's FIFO value, they do not
        each walk the stack from its oldest move."""
        product = self.env["product.product"].create(
            {
                "name": "Product FIFO Lot",
                "is_storable": True,
                "categ_id": self.category_marfa_fifo.id,
                "tracking": "lot",
                "lot_valuated": False,
            }
        )
        suppliers = self.env.ref("stock.stock_location_suppliers")
        customers = self.env.ref("stock.stock_location_customers")
        move_a = self._l10n_ro_lot_move(
            product, suppliers, self.location, 8, "LOT-A", price=28.93
        )
        move_b = self._l10n_ro_lot_move(
            product, suppliers, self.location, 20, "LOT-B", price=23.1125
        )
        moves_in = move_a | move_b

        def check(expected):
            quants = self.env["stock.quant"].search(
                [
                    ("product_id", "=", product.id),
                    ("location_id", "=", self.location.id),
                ]
            )
            self.assertEqual(len(quants), 2)
            quants.invalidate_recordset(["value"])
            moves_in.invalidate_recordset(["remaining_qty", "remaining_value"])
            self.assertAlmostEqual(
                sum(moves_in.mapped("remaining_value")), expected, places=2
            )
            self.assertAlmostEqual(sum(quants.mapped("value")), expected, places=2)
            # one quant valued alone gets the same share as in the batch
            for quant in quants:
                value = quant.value
                quant.invalidate_recordset(["value"])
                self.assertAlmostEqual(
                    self.env["stock.quant"].browse(quant.id).value, value, places=2
                )

        # 8 x 28.93 + 20 x 23.1125, not 8 x 28.93 counted for each lot
        check(693.69)
        # a delivery of lot B takes the oldest move of the location first
        self._l10n_ro_lot_move(product, self.location, customers, 10, "LOT-B")
        check(18 * 23.1125)
