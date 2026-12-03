# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

LEVELS = [
    ("product", "Product"),
    ("category", "Category"),
    ("supplier", "Supplier"),
    ("zone", "Zone"),
]


class RetailMarkupRule(models.Model):
    """Minimum markup a shelf price has to keep over the unit cost.

    The most specific rule wins: product, then category (walking up the
    parent categories), then supplier, then zone. Within a level, a rule
    restricted to the zone wins over one valid in every zone.
    """

    _name = "l10n.ro.retail.markup.rule"
    _description = "Romania - Retail Minimum Markup Rule"
    _order = "level_sequence, zone_id, id"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    zone_id = fields.Many2one("l10n.ro.retail.zone", ondelete="cascade", index=True)
    partner_id = fields.Many2one(
        "res.partner", string="Supplier", ondelete="cascade", index=True
    )
    categ_id = fields.Many2one(
        "product.category", string="Product Category", ondelete="cascade"
    )
    product_id = fields.Many2one("product.product", ondelete="cascade", index=True)
    min_markup = fields.Float(string="Minimum Markup (%)", required=True)
    level = fields.Selection(LEVELS, compute="_compute_level", store=True)
    level_sequence = fields.Integer(compute="_compute_level", store=True)

    @api.depends("product_id", "categ_id", "partner_id")
    def _compute_level(self):
        for rule in self:
            if rule.product_id:
                rule.level, rule.level_sequence = "product", 1
            elif rule.categ_id:
                rule.level, rule.level_sequence = "category", 2
            elif rule.partner_id:
                rule.level, rule.level_sequence = "supplier", 3
            else:
                rule.level, rule.level_sequence = "zone", 4

    @api.constrains("product_id", "categ_id", "partner_id", "zone_id")
    def _check_scope(self):
        for rule in self:
            if not (
                rule.product_id or rule.categ_id or rule.partner_id or rule.zone_id
            ):
                raise ValidationError(
                    self.env._(
                        "A minimum markup rule needs a product, a category, a "
                        "supplier or a zone."
                    )
                )

    @api.model
    def _l10n_ro_find(self, product, partner=None, zone=None, company=None):
        """Most specific rule for ``product`` bought from ``partner`` and
        received in ``zone``; an empty recordset when none applies.

        Precedence: product > category (closest parent first) > supplier >
        zone. A rule set on another zone never applies; a rule without a zone
        applies everywhere, after the ones of the zone.
        """
        company = company or self.env.company
        zone_ids = [False] + ([zone.id] if zone else [])
        rules = self.search(
            [("company_id", "=", company.id), ("zone_id", "in", zone_ids)]
        )
        if not rules:
            return self.browse()
        partner = partner.commercial_partner_id if partner else partner

        def best(candidates):
            # The zone's own rule before a rule valid in every zone.
            return candidates.sorted(lambda r: (not r.zone_id, r.id))[:1]

        found = best(rules.filtered(lambda r: r.product_id == product))
        if found:
            return found
        categ = product.categ_id
        while categ:
            found = best(
                rules.filtered(
                    lambda r, c=categ: r.level == "category" and r.categ_id == c
                )
            )
            if found:
                return found
            categ = categ.parent_id
        if partner:
            found = best(
                rules.filtered(
                    lambda r: r.level == "supplier" and r.partner_id == partner
                )
            )
            if found:
                return found
        return best(rules.filtered(lambda r: r.level == "zone" and r.zone_id))
