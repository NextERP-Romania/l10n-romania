# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from collections import defaultdict
from datetime import datetime, time

from dateutil.relativedelta import relativedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


def _first_day_previous_month(records=None):
    return fields.Date.today().replace(day=1) - relativedelta(months=1)


class L10nRoPriceDifferenceAllocation(models.TransientModel):
    """Monthly allocation of the product price differences (348) to the
    products that left the stock, with the coefficient

        K = (opening 348 + 348 of the month)
            / (opening 345 + 345 entered in the month)

    applied, per category and warehouse, to the outgoing value at standard
    price. The stock of a warehouse has no account of its own when the
    warehouses share 345, so the denominator is taken from the quantities
    at standard price: closing stock + outflows of the month, which is the
    same amount.
    """

    _name = "l10n.ro.price.difference.allocation"
    _description = "Romania - Allocation of Product Price Differences"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    date_from = fields.Date(required=True, default=_first_day_previous_month)
    date_to = fields.Date(
        required=True,
        default=lambda self: fields.Date.today().replace(day=1) - relativedelta(days=1),
    )
    journal_id = fields.Many2one(
        "account.journal",
        required=True,
        check_company=True,
        domain="[('type', '=', 'general')]",
        default=lambda self: self.env.company.account_stock_journal_id,
    )
    category_ids = fields.Many2many(
        "product.category",
        string="Categories",
        default=lambda self: self._default_category_ids(),
        help="Categories valued at standard price. Each one has its own coefficient.",
    )
    line_ids = fields.One2many(
        "l10n.ro.price.difference.allocation.line",
        "wizard_id",
        compute="_compute_line_ids",
        store=True,
        readonly=True,
    )

    @api.model
    def _default_category_ids(self):
        return self.env["product.category"].search(
            [
                ("property_cost_method", "=", "standard"),
                ("property_valuation", "=", "real_time"),
            ]
        )

    @api.depends("date_from", "date_to", "category_ids")
    def _compute_line_ids(self):
        for wizard in self:
            commands = [Command.clear()]
            if wizard.date_from and wizard.date_to:
                commands += [
                    Command.create(vals) for vals in wizard._get_allocation_vals()
                ]
            wizard.line_ids = commands

    def _std_price(self, cache, product, date):
        key = (product.id, date)
        if key not in cache:
            cache[key] = product._get_standard_price_at_date(date)
        return cache[key]

    def _diff_balances(self, category, products, warehouses):
        """348 up to the end of the period, per warehouse. A line without
        warehouse goes to the warehouse that owns its account, if only one
        does."""
        accounts = {
            category._l10n_ro_get_price_difference_account(w) for w in warehouses
        }
        accounts.add(category._l10n_ro_get_price_difference_account())
        owner = defaultdict(set)
        for warehouse in warehouses:
            owner[category._l10n_ro_get_price_difference_account(warehouse)].add(
                warehouse
            )
        lines = self.env["account.move.line"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("parent_state", "=", "posted"),
                ("product_id", "in", products.ids),
                ("account_id", "in", [a.id for a in accounts if a]),
                ("date", "<=", self.date_to),
            ]
        )
        balances = defaultdict(float)
        for line in lines:
            warehouse = line.l10n_ro_warehouse_id
            if not warehouse and len(owner[line.account_id]) == 1:
                warehouse = next(iter(owner[line.account_id]))
            balances[warehouse] += line.balance
        return balances

    def _outflow_account(self, move, warehouse):
        """Where the outflow goes: the 348 of the receiving warehouse for a
        transfer, else the debit of the stock entry (711, 6xx)."""
        dest = move.location_dest_id
        if dest.usage == "internal" and dest.warehouse_id != warehouse:
            category = move.product_id.categ_id
            return (
                category._l10n_ro_get_price_difference_account(dest.warehouse_id),
                dest.warehouse_id,
            )
        accounts = move.product_id.product_tmpl_id.with_context(
            l10n_ro_stock_move=move
        ).get_product_accounts()
        debit = move.account_move_id.line_ids.filtered(
            lambda line: (
                line.balance > 0 and line.account_id != accounts["stock_valuation"]
            )
        )[:1].account_id
        return debit or accounts["expense"], warehouse

    def _get_allocation_vals(self):
        self.ensure_one()
        cache = {}
        vals = []
        company = self.company_id
        currency = company.currency_id
        end = datetime.combine(self.date_to, time.max)
        start = datetime.combine(self.date_from, time.min)
        Product = self.env["product.product"].with_context(active_test=False)
        warehouses = self.env["stock.warehouse"].search(
            [("company_id", "=", company.id)]
        )
        for category in self.category_ids.with_company(company):
            products = Product.search([("categ_id", "=", category._origin.id)])
            if not products:
                continue
            differences = self._diff_balances(category, products, warehouses)
            moves = self.env["stock.move"].search(
                [
                    ("company_id", "=", company.id),
                    ("product_id", "in", products.ids),
                    ("state", "=", "done"),
                    ("date", ">=", start),
                    ("date", "<=", end),
                    ("location_id.usage", "=", "internal"),
                ]
            )
            for warehouse in warehouses:
                outflows = defaultdict(float)
                for move in moves.filtered(
                    lambda m, w=warehouse: (
                        m.location_id.warehouse_id == w
                        and not (
                            m.location_dest_id.usage == "internal"
                            and m.location_dest_id.warehouse_id == w
                        )
                    )
                ):
                    qty = move.product_uom._compute_quantity(
                        move.quantity, move.product_id.uom_id
                    )
                    value = qty * self._std_price(
                        cache, move.product_id, move.date.date()
                    )
                    account, target = self._outflow_account(move, warehouse)
                    outflows[(move.product_id, account, target)] += value
                outflow_total = sum(outflows.values())
                closing = sum(
                    product.with_context(
                        to_date=end, warehouse_id=warehouse.id
                    ).qty_available
                    * self._std_price(cache, product, self.date_to)
                    for product in products
                )
                base = closing + outflow_total
                if not base or currency.is_zero(differences.get(warehouse, 0.0)):
                    continue
                coefficient = differences[warehouse] / base
                diff_account = category._l10n_ro_get_price_difference_account(warehouse)
                for (product, account, target), amount in outflows.items():
                    vals.append(
                        {
                            "category_id": category._origin.id,
                            "warehouse_id": warehouse.id,
                            "product_id": product.id,
                            "account_id": account.id,
                            "target_warehouse_id": target.id,
                            "price_difference_account_id": diff_account.id,
                            "outflow_value": amount,
                            "coefficient": coefficient * 100,
                            "amount": currency.round(amount * coefficient),
                        }
                    )
        return vals

    def action_confirm(self):
        self.ensure_one()
        done = self.env["account.move"].search_count(
            [
                ("company_id", "=", self.company_id.id),
                ("state", "=", "posted"),
                ("l10n_ro_price_difference_type", "=", "allocation"),
                ("date", ">=", self.date_from),
                ("date", "<=", self.date_to),
                ("line_ids.product_id.categ_id", "in", self.category_ids.ids),
            ]
        )
        if done:
            raise UserError(
                self.env._(
                    "The price differences of this period are already "
                    "allocated. Reverse that entry first."
                )
            )
        lines = self.line_ids.filtered(
            lambda line: not self.company_id.currency_id.is_zero(line.amount)
        )
        if not lines:
            raise UserError(self.env._("There is no price difference to allocate."))
        ref = self.env._(
            "Price differences allocation %(from)s - %(to)s",
            **{"from": self.date_from, "to": self.date_to},
        )
        entries = []
        for line in lines:
            entries += [
                (
                    line.account_id,
                    line.amount,
                    line.product_id,
                    line.target_warehouse_id,
                ),
                (
                    line.price_difference_account_id,
                    -line.amount,
                    line.product_id,
                    line.warehouse_id,
                ),
            ]
        move = self.company_id._l10n_ro_post_entry(
            self.journal_id, self.date_to, ref, "allocation", entries
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": move.id,
            "view_mode": "form",
        }


class L10nRoPriceDifferenceAllocationLine(models.TransientModel):
    _name = "l10n.ro.price.difference.allocation.line"
    _description = "Romania - Allocation of Product Price Differences Line"

    wizard_id = fields.Many2one(
        "l10n.ro.price.difference.allocation", required=True, ondelete="cascade"
    )
    category_id = fields.Many2one("product.category", readonly=True)
    warehouse_id = fields.Many2one("stock.warehouse", readonly=True)
    product_id = fields.Many2one("product.product", readonly=True)
    target_warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Receiving Warehouse",
        readonly=True,
        help="Warehouse of the outflow account: the receiving one for a "
        "transfer between warehouses.",
    )
    account_id = fields.Many2one(
        "account.account", string="Outflow Account", readonly=True
    )
    price_difference_account_id = fields.Many2one("account.account", readonly=True)
    outflow_value = fields.Monetary(
        string="Outflows at Standard", currency_field="currency_id", readonly=True
    )
    coefficient = fields.Float(string="K (%)", digits=(16, 4), readonly=True)
    amount = fields.Monetary(currency_field="currency_id", readonly=True)
    currency_id = fields.Many2one(related="wizard_id.company_id.currency_id")
