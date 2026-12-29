# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import CommonPosTest


@tagged("post_install", "-at_install")
class TestPosSessionMoves(CommonPosTest):
    @classmethod
    @CommonPosTest.setup_country("ro")
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += cls.env.ref("point_of_sale.group_pos_manager")
        cls.journal = cls.env["account.journal"].create(
            {"name": "Retail Stock", "code": "RSTK", "type": "general"}
        )
        cls.debit_account = cls.env["account.account"].create(
            {"name": "Markup", "code": "378999", "account_type": "asset_current"}
        )
        cls.credit_account = cls.env["account.account"].create(
            {"name": "Goods", "code": "371999", "account_type": "asset_current"}
        )

    def _session_picking(self, session):
        picking_type = session.config_id.picking_type_id
        product = self.env["product.product"].create(
            {"name": "Shelf Product", "is_storable": True}
        )
        return self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "location_id": picking_type.default_location_src_id.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
                "pos_session_id": session.id,
                "move_ids": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "product_uom_qty": 1,
                            "location_id": picking_type.default_location_src_id.id,
                            "location_dest_id": self.env.ref(
                                "stock.stock_location_customers"
                            ).id,
                        }
                    )
                ],
            }
        )

    def test_session_lists_the_markup_discharge(self):
        self.pos_config_usd.open_ui()
        session = self.pos_config_usd.current_session_id
        picking = self._session_picking(session)
        discharge = self.env["account.move"].create(
            {
                "journal_id": self.journal.id,
                "l10n_ro_extra_stock_move_id": picking.move_ids.id,
                "line_ids": [
                    Command.create(
                        {"account_id": self.debit_account.id, "debit": 10.0}
                    ),
                    Command.create(
                        {"account_id": self.credit_account.id, "credit": 10.0}
                    ),
                ],
            }
        )
        self.assertIn(discharge, session._get_related_account_moves())
        items = session.show_journal_items()
        lines = self.env["account.move.line"].search(items["domain"])
        self.assertIn(discharge, lines.move_id)
