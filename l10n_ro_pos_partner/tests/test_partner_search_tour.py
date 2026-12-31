# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.test_frontend import TestPointOfSaleHttpCommon


@tagged("post_install", "-at_install")
class TestL10nRoPosPartnerSearch(TestPointOfSaleHttpCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The till loads a single customer: the one searched for stays on
        # the server, as most customers of a busy shop do.
        cls.env["ir.config_parameter"].sudo().set_param(
            "point_of_sale.limited_customer_count", 1
        )
        cls.env["res.partner"].create(
            {"name": "Zz Phone Customer", "phone": "+40 712 345 678"}
        )

    def test_a_phone_number_finds_the_customer_on_the_server(self):
        self.main_pos_config.with_user(self.pos_user).open_ui()
        self.start_pos_tour("L10nRoPosPartnerSearchTour")
