# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare


class RetailMarkupProposal(models.Model):
    """Shelf prices a receipt would need to keep the minimum markup.

    Raised in draft when goods are received from a supplier into a shop of a
    zone at a cost the current zone shelf price no longer covers with the
    minimum markup. The zone manager reviews the proposed prices, adjusts the
    approved ones if needed, and approves: the prices are written on the zone
    pricelist, and the price change documents (Proces Verbal) of the shops
    are opened from there.
    """

    _name = "l10n.ro.retail.markup.proposal"
    _description = "Romania - Retail Shelf Price Proposal"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(required=True, readonly=True, default="/")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    zone_id = fields.Many2one("l10n.ro.retail.zone", required=True, index=True)
    manager_id = fields.Many2one(related="zone_id.manager_id", store=True)
    pricelist_id = fields.Many2one(related="zone_id.pricelist_id")
    picking_id = fields.Many2one("stock.picking", string="Receipt", readonly=True)
    partner_id = fields.Many2one("res.partner", string="Supplier", readonly=True)
    date = fields.Date(default=fields.Date.context_today, readonly=True)
    state = fields.Selection(
        [("draft", "Draft"), ("approved", "Approved"), ("cancel", "Cancelled")],
        default="draft",
        required=True,
        tracking=True,
    )
    approved_by_id = fields.Many2one("res.users", readonly=True)
    line_ids = fields.One2many(
        "l10n.ro.retail.markup.proposal.line", "proposal_id", copy=True
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                picking = self.env["stock.picking"].browse(vals.get("picking_id"))
                vals["name"] = self.env._(
                    "Price proposal %(ref)s", ref=picking.name or fields.Date.today()
                )
        proposals = super().create(vals_list)
        proposals._l10n_ro_notify_manager()
        return proposals

    def _l10n_ro_notify_manager(self):
        for proposal in self:
            user = proposal.manager_id
            if not user:
                continue
            proposal.message_subscribe(partner_ids=user.partner_id.ids)
            proposal.activity_schedule(
                "mail.mail_activity_data_todo",
                user_id=user.id,
                summary=self.env._("Approve shelf prices"),
                note=self.env._(
                    "Received goods no longer keep the minimum markup at the "
                    "current shelf price of zone %(zone)s.",
                    zone=proposal.zone_id.display_name,
                ),
            )

    def _l10n_ro_check_approver(self):
        user = self.env.user
        if user.has_group("stock.group_stock_manager"):
            return
        for proposal in self:
            if proposal.manager_id != user:
                raise AccessError(
                    self.env._(
                        "Only the manager of zone %(zone)s or an inventory "
                        "administrator can approve or cancel this proposal.",
                        zone=proposal.zone_id.display_name,
                    )
                )

    def action_approve(self):
        self._l10n_ro_check_approver()
        for proposal in self:
            if proposal.state != "draft":
                raise UserError(self.env._("Only draft proposals can be approved."))
            if not proposal.pricelist_id:
                raise UserError(
                    self.env._(
                        "Zone %(zone)s has no pricelist to write the prices on.",
                        zone=proposal.zone_id.display_name,
                    )
                )
            proposal.sudo().line_ids._l10n_ro_write_price()
            proposal.write({"state": "approved", "approved_by_id": self.env.uid})
            proposal.activity_feedback(["mail.mail_activity_data_todo"])
        return True

    def action_cancel(self):
        self._l10n_ro_check_approver()
        self.filtered(lambda p: p.state == "draft").write({"state": "cancel"})
        self.activity_unlink(["mail.mail_activity_data_todo"])
        return True

    def action_draft(self):
        self._l10n_ro_check_approver()
        self.filtered(lambda p: p.state == "cancel").write({"state": "draft"})
        return True


class RetailMarkupProposalLine(models.Model):
    _name = "l10n.ro.retail.markup.proposal.line"
    _description = "Romania - Retail Shelf Price Proposal Line"

    proposal_id = fields.Many2one(
        "l10n.ro.retail.markup.proposal", required=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="proposal_id.company_id", store=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    state = fields.Selection(related="proposal_id.state")
    product_id = fields.Many2one("product.product", required=True)
    picking_id = fields.Many2one(related="proposal_id.picking_id")
    current_price = fields.Monetary(
        string="Current Shelf Price", help="Zone shelf price, VAT included."
    )
    new_cost = fields.Monetary(string="New Unit Cost")
    max_cost = fields.Monetary(
        string="Highest Unit Cost",
        help="Highest unit cost among the goods received and the goods still "
        "in stock in the zone.",
    )
    min_markup = fields.Float(string="Minimum Markup (%)")
    proposed_price = fields.Monetary(help="Minimum shelf price, VAT included.")
    approved_price = fields.Monetary(
        help="Shelf price written on the zone pricelist, VAT included."
    )

    def _l10n_ro_write_price(self):
        """Fixed price rule per product on the zone pricelist.

        Written through the ordinary pricelist rule API, so the price change
        machinery of the shops sees the change and opens its documents.
        """
        Item = self.env["product.pricelist.item"]
        for line in self:
            pricelist = line.proposal_id.pricelist_id
            rounding = line.currency_id.rounding
            if (
                float_compare(line.approved_price, 0.0, precision_rounding=rounding)
                <= 0
            ):
                raise UserError(
                    self.env._(
                        "Set an approved price for %(product)s.",
                        product=line.product_id.display_name,
                    )
                )
            item = Item.search(
                [
                    ("pricelist_id", "=", pricelist.id),
                    ("applied_on", "=", "0_product_variant"),
                    ("product_id", "=", line.product_id.id),
                    ("compute_price", "=", "fixed"),
                    ("min_quantity", "<=", 1),
                    ("date_start", "=", False),
                    ("date_end", "=", False),
                ],
                limit=1,
            )
            if item:
                item.fixed_price = line.approved_price
            else:
                Item.create(
                    {
                        "pricelist_id": pricelist.id,
                        "applied_on": "0_product_variant",
                        "product_id": line.product_id.id,
                        "product_tmpl_id": line.product_id.product_tmpl_id.id,
                        "compute_price": "fixed",
                        "fixed_price": line.approved_price,
                    }
                )
