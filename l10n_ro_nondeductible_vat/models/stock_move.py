# Copyright (C) 2021 Dakai Soft SRL
# Copyright (C) 2021 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models


class StockMove(models.Model):
    _name = "stock.move"
    _inherit = ["stock.move", "l10n.ro.mixin"]

    l10n_ro_nondeductible_situation_id = fields.Many2one(
        "l10n.ro.nondeductible.situation",
        string="Romania - Non Deductible Situation",
        compute="_compute_l10n_ro_nondeductible_situation_id",
        store=True,
        readonly=False,
        check_company=True,
        domain="[('usage', 'in', ('stock', 'all'))]",
        copy=False,
    )
    l10n_ro_self_invoice_id = fields.Many2one(
        "account.move",
        string="Romania - Self-Invoice",
        copy=False,
        readonly=True,
        help="Self-invoice that collects the VAT of the goods given away free "
        "of charge.",
    )
    l10n_ro_nondeductible_tax_id = fields.Many2one(
        "account.tax",
        string="Romania - Non Deductible Tax",
        compute="_compute_l10n_ro_nondeductible_tax",
        store=True,
        readonly=False,
        copy=False,
    )
    l10n_ro_nondeductible_percent = fields.Selection(
        [("0", "Deductible"), ("50", "50% Nondeductible"), ("100", "Nondeductible")],
        string="Romania - Non Deductible Percent",
        compute="_compute_l10n_ro_nondeductible_tax",
        store=True,
        readonly=False,
        # Computed with the tax: a value copied here would stop the tax
        # from being computed on a return.
        copy=False,
    )
    l10n_ro_nondeductible_usage = fields.Boolean(
        compute="_compute_l10n_ro_nondeductible_usage",
        string="Romania - Allow Non Deductible",
    )

    @api.depends("picking_type_id", "origin_returned_move_id")
    def _compute_l10n_ro_nondeductible_situation_id(self):
        for move in self:
            origin = move.origin_returned_move_id
            move.l10n_ro_nondeductible_situation_id = (
                origin.l10n_ro_nondeductible_situation_id
                or move.picking_type_id.l10n_ro_nondeductible_situation_id
                or move.l10n_ro_nondeductible_situation_id
            )

    @api.depends(
        "l10n_ro_nondeductible_situation_id", "product_id", "origin_returned_move_id"
    )
    def _compute_l10n_ro_nondeductible_tax(self):
        """The situation gives the tax (the non-deductible tax mapped from
        the purchase tax of the product) and the percent. A return reverses
        its origin move with the same tax and percent."""
        for move in self:
            origin = move.origin_returned_move_id
            if origin.l10n_ro_nondeductible_tax_id:
                move.l10n_ro_nondeductible_tax_id = origin.l10n_ro_nondeductible_tax_id
                move.l10n_ro_nondeductible_percent = (
                    origin.l10n_ro_nondeductible_percent
                )
                continue
            situation = move.l10n_ro_nondeductible_situation_id
            if not situation:
                move.l10n_ro_nondeductible_tax_id = move.l10n_ro_nondeductible_tax_id
                move.l10n_ro_nondeductible_percent = (
                    move.l10n_ro_nondeductible_percent or "0"
                )
                continue
            company = move.company_id or self.env.company
            taxes = move.product_id.with_company(company).supplier_taxes_id.filtered(
                lambda t, c=company: t.company_id == c and t.amount_type != "fixed"
            )
            tax = situation._map_taxes(taxes)[:1]
            if not tax:
                tax = situation.tax_mapping_ids[:1].tax_dest_id
            move.l10n_ro_nondeductible_tax_id = tax
            if situation.stock_vat_treatment == "collect":
                # The VAT is collected, the deduction is not adjusted.
                move.l10n_ro_nondeductible_percent = "0"
            else:
                move.l10n_ro_nondeductible_percent = situation.vat_nondeductible_percent

    def _l10n_ro_checkUsageLocation(self, listUsageLocation):
        permit_location_usage = ["usage_giving", "consume", "inventory"]
        return any([u in permit_location_usage for u in listUsageLocation])

    @api.depends("location_dest_id", "location_id")
    def _compute_l10n_ro_nondeductible_usage(self):
        for s in self:
            if s.is_l10n_ro_record:
                s.l10n_ro_nondeductible_usage = self._l10n_ro_checkUsageLocation(
                    [s.location_dest_id.usage, s.location_id.usage]
                )
            else:
                s.l10n_ro_nondeductible_usage = False

    def _create_account_move(self):
        # When a stock move carries a non-deductible tax, the VAT was already
        # deducted on reception, so the stock valuation entry must not generate
        # a fresh deductible VAT line (and the balancing line that comes with
        # it). The `l10n_ro_exclude_from_stock` context drops that tax line and
        # keeps only the non-deductible reversal. This mirrors what
        # stock.quant._apply_inventory does for inventory adjustments.
        if any(
            move.is_l10n_ro_record and move.l10n_ro_nondeductible_tax_id
            for move in self
        ):
            self = self.with_context(l10n_ro_exclude_from_stock=True)
        return super()._create_account_move()

    def _l10n_ro_is_vat_collection(self):
        return (
            self.l10n_ro_nondeductible_situation_id.stock_vat_treatment == "collect"
            and self.l10n_ro_nondeductible_tax_id.type_tax_use == "sale"
        )

    def _get_account_move_line_vals(self):
        # For nondeductible operation, add the taxes to the expense debit line
        res = super()._get_account_move_line_vals()
        if self.is_l10n_ro_record and self._l10n_ro_is_vat_collection():
            # The VAT is collected through the self-invoice, see
            # ``_l10n_ro_create_self_invoices``.
            return res
        if self.is_l10n_ro_record and self.l10n_ro_nondeductible_tax_id:
            for line in res:
                account = self.env["account.account"].browse(line["account_id"])
                if account.account_type == "expense":
                    line.update(
                        {
                            "l10n_ro_nondeductible_situation_id": (
                                self.l10n_ro_nondeductible_situation_id.id
                            ),
                            "tax_ids": [(6, 0, [self.l10n_ro_nondeductible_tax_id.id])],
                            "deductible_amount": 100
                            - int(self.l10n_ro_nondeductible_percent),
                        }
                    )
        return res

    def _l10n_ro_update_fifo_split_move_vals(
        self, move, new_move_vals, fifo_item, fifo_quantity
    ):
        """Updates the move vals for a FIFO split move."""
        res = super()._l10n_ro_update_fifo_split_move_vals(
            move, new_move_vals, fifo_item, fifo_quantity
        )
        new_move_vals.update(
            {
                "l10n_ro_nondeductible_usage": move.l10n_ro_nondeductible_usage,
                "l10n_ro_nondeductible_situation_id": (
                    move.l10n_ro_nondeductible_situation_id.id
                ),
                "l10n_ro_nondeductible_tax_id": move.l10n_ro_nondeductible_tax_id.id,
                "l10n_ro_nondeductible_percent": move.l10n_ro_nondeductible_percent,
            }
        )
        return res

    def _action_done(self, cancel_backorder=False):
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        moves.filtered(
            lambda m: m.state == "done"
            and m.is_l10n_ro_record
            and not m.l10n_ro_self_invoice_id
            and m._l10n_ro_is_vat_collection()
        )._l10n_ro_create_self_invoices()
        return moves

    def _l10n_ro_create_self_invoices(self):
        """One draft self-invoice per picking, in the name of the company, at
        the cost of the goods; a return gets a credit note. Posting it closes
        the receivable against the non-deductible VAT expense, see
        ``account.move._l10n_ro_close_self_invoice``."""
        groups = {}
        for move in self:
            is_return = bool(move.origin_returned_move_id) or "return" in (
                move.l10n_ro_move_type or ""
            )
            key = (move.picking_id, move.l10n_ro_nondeductible_situation_id, is_return)
            groups.setdefault(key, self.env["stock.move"])
            groups[key] |= move
        for (picking, situation, is_return), moves in groups.items():
            company = moves.company_id[:1]
            account = (
                situation.expense_account_id or company.l10n_ro_nondeductible_account_id
            )
            journal = situation.self_invoice_journal_id or self.env[
                "l10n.ro.nondeductible.situation"
            ]._l10n_ro_self_invoice_journal(company)
            lines = []
            for move in moves:
                qty = move.product_uom_qty or move.quantity
                price_unit = abs(move.value) / qty if qty else 0.0
                lines.append(
                    (
                        0,
                        0,
                        {
                            "product_id": move.product_id.id,
                            "name": move.product_id.display_name,
                            "quantity": qty,
                            "product_uom_id": move.product_uom.id,
                            "price_unit": price_unit,
                            "account_id": account.id,
                            "tax_ids": [(6, 0, move.l10n_ro_nondeductible_tax_id.ids)],
                            "l10n_ro_nondeductible_situation_id": situation.id,
                            "l10n_ro_nondeductible_expense": True,
                        },
                    )
                )
            invoice = self.env["account.move"].create(
                {
                    "move_type": "out_refund" if is_return else "out_invoice",
                    "journal_id": journal.id,
                    "partner_id": company.partner_id.id,
                    "company_id": company.id,
                    "invoice_date": fields.Date.context_today(self),
                    "fiscal_position_id": False,
                    "invoice_origin": picking.name or moves[:1].reference,
                    "ref": self.env._("Goods given free of charge"),
                    "l10n_ro_is_self_invoice": True,
                    "invoice_line_ids": lines,
                }
            )
            moves.l10n_ro_self_invoice_id = invoice
