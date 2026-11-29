# Copyright (C) 2021 Dakai Soft SRL
# Copyright (C) 2021 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).


from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.sql import column_exists, create_column


class AccountMoveLine(models.Model):
    _name = "account.move.line"
    _inherit = ["account.move.line", "l10n.ro.mixin"]

    l10n_ro_nondeductible_percent = fields.Selection(
        [("0", "Deductible"), ("50", "50% Nondeductible"), ("100", "Nondeductible")],
        string="Romania - Non Deductible Percent",
        compute="_compute_l10n_ro_nondeductible_amount",
        inverse="_inverse_l10n_ro_nondeductible_amount",
        store=True,
        readonly=False,
    )
    l10n_ro_nondeductible_situation_id = fields.Many2one(
        "l10n.ro.nondeductible.situation",
        string="Romania - Non Deductible Situation",
        compute="_compute_l10n_ro_nondeductible_situation_id",
        store=True,
        readonly=False,
        precompute=True,
        check_company=True,
        domain="[('usage', 'in', ('invoice', 'all'))]",
    )
    l10n_ro_nondeductible_expense = fields.Boolean(
        string="Romania - Non Deductible Expense",
        copy=False,
        readonly=True,
        help="The journal item is a non-deductible expense of its situation "
        "(non-deductible part of the expense, non-deductible VAT): it is "
        "reported on the row of the situation in the profit tax return.",
    )
    l10n_ro_non_deductible_line_id = fields.Many2one(
        "account.move.line",
        copy=False,
        string="Romania - Non Deductible Line",
        ondelete="set null",
        index=True,
    )
    display_type = fields.Selection(
        selection_add=[("non_deductible_tax_ro", "Romania - Non Deductible Tax")],
        ondelete={"non_deductible_tax_ro": "cascade"},
    )

    def _auto_init(self):
        if not column_exists(
            self.env.cr, "account_move_line", "l10n_ro_nondeductible_percent"
        ):
            create_column(
                self.env.cr,
                "account_move_line",
                "l10n_ro_nondeductible_percent",
                "character varying",
            )
        return super()._auto_init()

    @api.depends("product_id")
    def _compute_l10n_ro_nondeductible_situation_id(self):
        for line in self:
            move = line.move_id
            if (
                line.display_type in ("product", False)
                and line.product_id
                and move.company_id.l10n_ro_accounting
                and move.is_purchase_document(include_receipts=True)
            ):
                product = line.product_id.with_company(move.company_id)
                situation = product.l10n_ro_nondeductible_situation_id
                if situation.usage not in ("invoice", "all"):
                    situation = situation.browse()
                line.l10n_ro_nondeductible_situation_id = situation
            else:
                line.l10n_ro_nondeductible_situation_id = (
                    line.l10n_ro_nondeductible_situation_id
                )

    def _get_computed_taxes(self):
        taxes = super()._get_computed_taxes()
        situation = self.l10n_ro_nondeductible_situation_id
        if situation and self.move_id.is_purchase_document(include_receipts=True):
            taxes = situation._map_taxes(taxes)
        return taxes

    def _l10n_ro_apply_nondeductible_situation(self):
        """The situation chooses the tax and the deductibility of the line."""
        for line in self:
            if not line.move_id.is_purchase_document(include_receipts=True):
                continue
            situation = line.l10n_ro_nondeductible_situation_id
            taxes = situation._unmap_taxes(line.tax_ids, line.company_id)
            if situation:
                taxes = situation._map_taxes(taxes)
            deductible = 100
            if situation and not any(
                tax._l10n_ro_splits_nondeductible_vat()
                for tax in taxes.filtered(lambda t: t.amount_type != "fixed")
            ):
                deductible = 100 - int(situation.vat_nondeductible_percent)
            vals = {}
            if taxes != line.tax_ids:
                vals["tax_ids"] = [Command.set(taxes.ids)]
            if line.deductible_amount != deductible:
                vals["deductible_amount"] = deductible
            if vals:
                # One write: the invoice sync must not run between the tax
                # and the deductibility change. In the form (onchange) the
                # line is a new record: assign, never write.
                if line._origin == line:
                    line.write(vals)
                else:
                    line.update(vals)

    @api.onchange("l10n_ro_nondeductible_situation_id")
    def _onchange_l10n_ro_nondeductible_situation_id(self):
        self._l10n_ro_apply_nondeductible_situation()

    @api.depends("deductible_amount")
    def _compute_l10n_ro_nondeductible_amount(self):
        for line in self:
            ded_perc = int(100 - line.deductible_amount)
            if ded_perc in (50, 100):
                line.l10n_ro_nondeductible_percent = str(ded_perc)
            else:
                line.l10n_ro_nondeductible_percent = "0"

    @api.onchange("l10n_ro_nondeductible_percent")
    def _inverse_l10n_ro_nondeductible_amount(self):
        for line in self:
            if line.l10n_ro_nondeductible_percent:
                line.deductible_amount = 100 - int(line.l10n_ro_nondeductible_percent)

    def _compute_is_storno(self):
        res = super()._compute_is_storno()
        nd_ro_lines = self.filtered(
            lambda move_line: move_line.company_id.l10n_ro_accounting
            and move_line.display_type == "non_deductible_product"
            and move_line.name != self.env._("private part")
        )
        nd_ro_lines.is_storno = True
        return res

    @api.constrains("deductible_amount")
    def _constrains_deductible_amount(self):
        ro_move_lines = self.filtered(
            lambda line: line.move_id.company_id.l10n_ro_accounting
        )
        res = False
        if self - ro_move_lines:
            res = super(
                AccountMoveLine, self - ro_move_lines
            )._constrains_deductible_amount()
        for line in ro_move_lines:
            if line.deductible_amount not in (0, 50, 100):
                raise ValidationError(
                    self.env._("The deductibility must be a value between 0 and 100.")
                )
            if line.move_id.is_sale_document() and line.deductible_amount != 100:
                raise ValidationError(
                    self.env._(
                        "Sales document doesn't allow for deductibility of "
                        "product/services."
                    )
                )
            if line.move_id.stock_move_ids and line.tax_ids:
                # We need to check this validation since when setting up
                # deductible_amount, the stock move is not linked with
                # the account move, this is done after.
                if hasattr(line.move_id.stock_move_ids, "l10n_ro_move_type"):
                    l10n_ro_move_type = line.move_id.stock_move_ids.l10n_ro_move_type
                    types_allow_ndeductibility = [
                        "minus_inventory",
                        "consumption",
                        "consumption_return",
                        "usage_giving",
                        "usage_giving_return",
                    ]

                    if l10n_ro_move_type not in types_allow_ndeductibility:
                        raise ValidationError(
                            self.env._(
                                "Only stock moves of type %(types)s allow for "
                                "non-deductibility of product/services.",
                                types=", ".join(types_allow_ndeductibility),
                            )
                        )
        return res

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        with_situation = lines.filtered(
            lambda line: line.l10n_ro_nondeductible_situation_id
            and line.display_type == "product"
        )
        for line, vals in zip(lines, vals_list, strict=True):
            if line in with_situation and "deductible_amount" not in vals:
                line._l10n_ro_apply_nondeductible_situation()
        to_remove_lines = self.env["account.move.line"]
        for line in lines.filtered(lambda aml: aml.company_id.l10n_ro_accounting):
            # Remove the lines marked to be removed from stock non deductible
            # On the valuation entry of a non-deductible stock move the VAT
            # was deducted on reception: the tax line core computes from the
            # tax of the expense line is never booked (it would deduct the VAT
            # again, balanced on the journal account). Only the
            # non-deductible adjustment stays.
            if (
                self.env.context.get("l10n_ro_exclude_from_stock")
                and line.tax_repartition_line_id.repartition_type == "tax"
            ):
                to_remove_lines |= line
        lines -= to_remove_lines
        to_remove_lines.with_context(dynamic_unlink=True).sudo().unlink()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if "l10n_ro_nondeductible_situation_id" in vals and not (
            {"tax_ids", "deductible_amount"} & set(vals)
        ):
            self.filtered(
                lambda line: line.display_type == "product"
            )._l10n_ro_apply_nondeductible_situation()
        return res
