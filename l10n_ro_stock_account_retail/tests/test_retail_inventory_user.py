# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import Command
from odoo.tests import tagged

from .common import TestRetailCommon


@tagged("post_install", "-at_install")
class TestRetailInventoryUser(TestRetailCommon):
    """A shop manager receives goods into a retail shop with the rights of
    his job - Inventory / User and Purchase / User - and no accounting ones."""

    def test_inventory_user_validates_a_retail_receipt(self):
        user = self.env["res.users"].create(
            {
                "name": "Shop manager",
                "login": "ro_retail_inventory_user",
                "company_id": self.env.company.id,
                "company_ids": [Command.set(self.env.company.ids)],
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("stock.group_stock_user").id,
                            self.env.ref("purchase.group_purchase_user").id,
                        ]
                    )
                ],
            }
        )
        po = self.env["purchase.order"].create(
            {
                "partner_id": self.supplier_1.id,
                "picking_type_id": self.warehouse_mag1.in_type_id.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.product_retail.id,
                            "product_qty": 4,
                            "price_unit": 50.0,
                        }
                    )
                ],
            }
        )
        po.button_confirm()
        picking = po.picking_ids.with_user(user)
        picking.move_ids._set_quantity_done(4)
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        extra_move = self.env["account.move"].search(
            [("l10n_ro_extra_stock_move_id", "=", picking.move_ids.id)]
        )
        self.assertTrue(extra_move, "No retail markup move created")
        self.assertEqual(extra_move.state, "posted")
