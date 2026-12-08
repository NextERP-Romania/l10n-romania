# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from collections import defaultdict
from datetime import datetime

from odoo import Command, models
from odoo.exceptions import UserError


class MrpAccountWipAccounting(models.TransientModel):
    _inherit = "mrp.account.wip.accounting"

    def _get_line_vals(self, productions=False, date=False):
        """Romanian WIP: the components handed to production are consumed
        (601 = 301) and the whole cost goes to stock (331 = 711), instead of
        moving the components from 301 straight to 331."""
        company = self.env.company
        if not company.l10n_ro_accounting or company.l10n_ro_wip_mode != "wizard":
            return super()._get_line_vals(productions=productions, date=date)
        productions = productions or self.env["mrp.production"]
        if not date:
            date = datetime.now().replace(hour=23, minute=59, second=59)
        wip_account, production_account = company._l10n_ro_wip_accounts()
        valuation = defaultdict(float)
        expense = defaultdict(float)
        for ml in productions.move_raw_ids.move_line_ids:
            if not ml.picked or not ml.quantity or ml.date > date:
                continue
            product = ml.product_id
            unit_cost = (
                product.lot_valuated and ml.lot_id and ml.lot_id.standard_price
            ) or product.standard_price
            value = ml.quantity_product_uom * unit_cost
            accounts = product.product_tmpl_id.get_product_accounts()
            valuation[accounts["stock_valuation"]] += value
            expense[accounts["expense"]] += value
        components = sum(valuation.values())
        conversion = productions.workorder_ids._cal_cost(date)
        label = self.env._(
            "Manufacturing WIP - %(orders_list)s",
            orders_list=productions.mapped("name") or self.env._("Manual Entry"),
        )
        lines = [
            Command.create(
                {
                    "label": self.env._("WIP - Component Consumption"),
                    "debit": value,
                    "account_id": account.id,
                }
            )
            for account, value in expense.items()
        ]
        lines += [
            Command.create(
                {
                    "label": self.env._("WIP - Component Value"),
                    "credit": value,
                    "account_id": account.id,
                }
            )
            for account, value in valuation.items()
        ]
        lines += [
            Command.create(
                {
                    "label": self.env._("WIP - Production Cost"),
                    "credit": components + conversion,
                    "account_id": production_account.id,
                }
            ),
            Command.create(
                {
                    "label": label,
                    "debit": components + conversion,
                    "account_id": wip_account.id,
                }
            ),
        ]
        return lines

    def confirm(self):
        company = self.env.company
        if company.l10n_ro_accounting and company.l10n_ro_wip_mode != "wizard":
            raise UserError(
                self.env._(
                    "The work in progress is booked as it is recorded "
                    "(Settings > Manufacturing > Work in Progress)."
                )
            )
        return super().confirm()
