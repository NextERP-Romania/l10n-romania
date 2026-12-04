# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestRenderComment(TransactionCase):
    def test_inventory_user_renders_the_reception_comment(self):
        """The reception comment reads the partner and the delegate; a user
        outside the Mail Template Editor group (a shop manager printing the
        receipt) must still get it rendered."""
        user = self.env["res.users"].create(
            {
                "name": "Shop manager",
                "login": "ro_comment_inventory_user",
                "group_ids": [Command.set([self.env.ref("stock.group_stock_user").id])],
            }
        )
        self.assertFalse(user.has_group("mail.group_mail_template_editor"))
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)], limit=1
        )
        partner = self.env["res.partner"].create({"name": "Comment vendor"})
        picking = self.env["stock.picking"].create(
            {
                "partner_id": partner.id,
                "picking_type_id": warehouse.in_type_id.id,
                "location_id": self.env.ref("stock.stock_location_suppliers").id,
                "location_dest_id": warehouse.lot_stock_id.id,
            }
        )
        comment = self.env.ref(
            "l10n_ro_stock_picking_comment_template.l10n_ro_picking_in_up"
        )
        # The reports render the templates with the QWeb engine.
        text = picking.with_user(user).render_comment(comment, engine="qweb")
        self.assertIn("Comment vendor", text)
