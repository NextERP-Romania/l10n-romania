# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from odoo.addons.l10n_ro_stock_account_retail.tests.common import (
    TestRetailCommon,
)


@tagged("post_install", "-at_install")
class TestRetailMarkupRule(TestRetailCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        cls.zone_manager = new_test_user(
            cls.env,
            login="zone_manager",
            groups="stock.group_stock_user,base.group_user",
        )
        cls.other_user = new_test_user(
            cls.env,
            login="other_stock_user",
            groups="stock.group_stock_user,base.group_user",
        )
        Item = cls.env["product.pricelist.item"].with_context(
            skip_retail_price_change=True
        )
        # National -> zone -> shop, as the shops are priced in production.
        cls.zone_pricelist = cls.env["product.pricelist"].create(
            {
                "name": "Pret raft zona",
                "currency_id": company.currency_id.id,
                "company_id": company.id,
            }
        )
        Item.create(
            {
                "pricelist_id": cls.zone_pricelist.id,
                "applied_on": "3_global",
                "compute_price": "formula",
                "base": "list_price",
                "price_discount": 0.0,
            }
        )
        cls.pricelist_mag1.item_ids.with_context(skip_retail_price_change=True).write(
            {"base": "pricelist", "base_pricelist_id": cls.zone_pricelist.id}
        )
        cls.zone = cls.env["l10n.ro.retail.zone"].create(
            {
                "name": "Zona Vest",
                "manager_id": cls.zone_manager.id,
                "pricelist_id": cls.zone_pricelist.id,
                "min_markup": 50.0,
            }
        )
        cls.warehouse_mag1.l10n_ro_retail_zone_id = cls.zone
        # 1500 net + 19% VAT: exactly a 50% markup over a cost of 1000.
        cls.product = cls.env["product.product"].create(
            {
                "name": "Whisky",
                "is_storable": True,
                "categ_id": cls.category_marfa_avg.id,
                "list_price": 1785.0,
                "standard_price": 1000.0,
                "taxes_id": [(6, 0, cls.tax_19.ids)],
            }
        )
        cls.Rule = cls.env["l10n.ro.retail.markup.rule"]
        cls.Proposal = cls.env["l10n.ro.retail.markup.proposal"]

    def _proposals(self, picking_moves):
        return self.Proposal.search([("picking_id", "=", picking_moves.picking_id.id)])

    def test_precedence(self):
        """Product, then category (walking up), then supplier, then zone."""
        parent = self.env["product.category"].create({"name": "Spirits"})
        child = self.env["product.category"].create(
            {"name": "Whisky", "parent_id": parent.id}
        )
        product = self.env["product.product"].create(
            {"name": "Blend", "is_storable": True, "categ_id": child.id}
        )
        supplier = self.supplier_1

        def find():
            return self.Rule._l10n_ro_find(product, partner=supplier, zone=self.zone)

        self.assertEqual(find().min_markup, 50.0)
        supplier_rule = self.Rule.create({"partner_id": supplier.id, "min_markup": 40})
        self.assertEqual(find(), supplier_rule)
        parent_rule = self.Rule.create({"categ_id": parent.id, "min_markup": 30})
        self.assertEqual(find(), parent_rule)
        child_rule = self.Rule.create({"categ_id": child.id, "min_markup": 25})
        self.assertEqual(find(), child_rule)
        product_rule = self.Rule.create({"product_id": product.id, "min_markup": 20})
        self.assertEqual(find(), product_rule)
        # The zone's own rule wins over a rule valid everywhere, same level.
        zone_product_rule = self.Rule.create(
            {"product_id": product.id, "zone_id": self.zone.id, "min_markup": 10}
        )
        self.assertEqual(find(), zone_product_rule)
        # A rule of another zone never applies.
        other_zone = self.env["l10n.ro.retail.zone"].create({"name": "Other"})
        (product_rule | zone_product_rule).unlink()
        self.Rule.create(
            {"product_id": product.id, "zone_id": other_zone.id, "min_markup": 5}
        )
        self.assertEqual(find(), child_rule)
        child_rule.unlink()
        self.assertEqual(find(), parent_rule)
        parent_rule.unlink()
        self.assertEqual(find(), supplier_rule)
        supplier_rule.unlink()
        self.assertEqual(find().min_markup, 50.0)

    def test_cheaper_purchase_keeps_price(self):
        """Stock bought at 1000 with 50% needs 1500 (+VAT); a new purchase at
        800 would only need 1200, so the shelf price stays and nothing is
        proposed."""
        _po, moves = self._do_purchase_receipt(
            self.warehouse_mag1, self.product, 5, 1000
        )
        self.assertFalse(self._proposals(moves))
        _po, moves = self._do_purchase_receipt(
            self.warehouse_mag1, self.product, 5, 800
        )
        self.assertFalse(self._proposals(moves))

    def test_dearer_purchase_proposes_and_approves(self):
        """A purchase at 1100 needs 1650 + VAT = 1963.50 > 1785: proposal,
        approved by the zone manager, written on the zone pricelist, and the
        shop gets a draft price change document."""
        self._do_purchase_receipt(self.warehouse_mag1, self.product, 5, 1000)
        _po, moves = self._do_purchase_receipt(
            self.warehouse_mag1, self.product, 5, 1100
        )
        proposal = self._proposals(moves)
        self.assertEqual(len(proposal), 1)
        self.assertEqual(proposal.state, "draft")
        line = proposal.line_ids
        self.assertEqual(line.product_id, self.product)
        self.assertAlmostEqual(line.current_price, 1785.0)
        self.assertAlmostEqual(line.new_cost, 1100.0)
        self.assertAlmostEqual(line.min_markup, 50.0)
        self.assertAlmostEqual(line.proposed_price, 1963.5)
        self.assertEqual(
            proposal.activity_ids.user_id,
            self.zone_manager,
            "The zone manager must get an activity",
        )

        with self.assertRaises(AccessError):
            proposal.with_user(self.other_user).action_approve()

        proposal.with_user(self.zone_manager).action_approve()
        self.assertEqual(proposal.state, "approved")
        item = self.zone_pricelist.item_ids.filtered(
            lambda i: i.product_id == self.product
        )
        self.assertEqual(item.fixed_price, 1963.5)
        self.assertAlmostEqual(
            self.pricelist_mag1._get_product_price(self.product, 1.0), 1963.5
        )
        document = self.env["l10n.ro.retail.price.change"].search(
            [
                ("warehouse_id", "=", self.warehouse_mag1.id),
                ("state", "=", "draft"),
            ]
        )
        self.assertTrue(document, "A draft price change document is expected")
        pv_line = document.line_ids.filtered(lambda ln: ln.product_id == self.product)
        self.assertAlmostEqual(pv_line.new_price_with_vat, 1963.5)
        self.assertEqual(pv_line.quantity, 10)

    def test_older_dearer_stock_drives_price(self):
        """Old stock at 1100 already in the zone, new purchase at 800: the
        proposal follows the old stock, not the new cost."""
        self.zone.min_markup = 0.0
        self._do_purchase_receipt(self.warehouse_mag1, self.product, 5, 1100)
        self.zone.min_markup = 50.0
        _po, moves = self._do_purchase_receipt(
            self.warehouse_mag1, self.product, 5, 800
        )
        line = self._proposals(moves).line_ids
        self.assertAlmostEqual(line.new_cost, 800.0)
        self.assertAlmostEqual(line.max_cost, 1100.0)
        self.assertAlmostEqual(line.proposed_price, 1963.5)
