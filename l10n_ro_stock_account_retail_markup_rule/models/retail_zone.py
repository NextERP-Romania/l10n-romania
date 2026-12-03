# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models


class RetailZone(models.Model):
    """A group of retail shops priced together, under one manager.

    The zone pricelist sits between the national shelf pricelist and the
    pricelist of each shop: the shop pricelists are based on it, and it is
    based on the national one. A price approved for the zone is therefore
    written once, on the zone pricelist, and reaches every shop of the zone.
    """

    _name = "l10n.ro.retail.zone"
    _description = "Romania - Retail Zone"
    _inherit = ["mail.thread"]
    _order = "name"

    name = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    manager_id = fields.Many2one(
        "res.users",
        string="Zone Manager",
        tracking=True,
        help="Approves the shelf price proposals raised for the shops of the zone.",
    )
    state_ids = fields.Many2many(
        "res.country.state",
        string="Counties",
        domain="[('country_id.code', '=', 'RO')]",
        help="Counties covered by the zone. Used to assign the retail "
        "warehouses whose address is in one of them.",
    )
    pricelist_id = fields.Many2one(
        "product.pricelist",
        string="Zone Pricelist",
        tracking=True,
        help="Shelf pricelist of the zone (VAT included). The pricelists of "
        "the shops in the zone are based on it; approved proposals write "
        "their prices here.",
    )
    warehouse_ids = fields.One2many(
        "stock.warehouse", "l10n_ro_retail_zone_id", string="Retail Warehouses"
    )
    min_markup = fields.Float(
        string="Default Minimum Markup (%)",
        compute="_compute_min_markup",
        inverse="_inverse_min_markup",
        help="Minimum markup of the zone, applied when no product, category "
        "or supplier rule matches.",
    )
    rule_ids = fields.One2many("l10n.ro.retail.markup.rule", "zone_id")
    proposal_count = fields.Integer(compute="_compute_proposal_count")

    def _zone_rule(self):
        self.ensure_one()
        return self.rule_ids.filtered(
            lambda r: not r.product_id and not r.categ_id and not r.partner_id
        )[:1]

    @api.depends("rule_ids.min_markup")
    def _compute_min_markup(self):
        for zone in self:
            zone.min_markup = zone._zone_rule().min_markup

    def _inverse_min_markup(self):
        for zone in self:
            rule = zone._zone_rule()
            if rule:
                rule.min_markup = zone.min_markup
            elif zone.min_markup:
                self.env["l10n.ro.retail.markup.rule"].create(
                    {
                        "zone_id": zone.id,
                        "company_id": zone.company_id.id,
                        "min_markup": zone.min_markup,
                    }
                )

    def _compute_proposal_count(self):
        groups = dict(
            self.env["l10n.ro.retail.markup.proposal"]._read_group(
                [("zone_id", "in", self.ids)], ["zone_id"], ["__count"]
            )
        )
        for zone in self:
            zone.proposal_count = groups.get(zone, 0)

    def action_assign_warehouses_by_county(self):
        """Put in the zone the retail warehouses whose address is in one of
        its counties."""
        for zone in self:
            if not zone.state_ids:
                continue
            warehouses = self.env["stock.warehouse"].search(
                [
                    ("company_id", "=", zone.company_id.id),
                    ("l10n_ro_retail", "=", True),
                    ("partner_id.state_id", "in", zone.state_ids.ids),
                ]
            )
            warehouses.l10n_ro_retail_zone_id = zone

    def action_view_proposals(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "l10n_ro_stock_account_retail_markup_rule.action_retail_markup_proposal"
        )
        action["domain"] = [("zone_id", "=", self.id)]
        action["context"] = {"default_zone_id": self.id}
        return action
