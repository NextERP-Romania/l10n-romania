# Copyright (C) 2025 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import logging

from odoo import models

_logger = logging.getLogger(__name__)


class StockQuant(models.Model):
    _name = "stock.quant"
    _inherit = ["stock.quant", "l10n.ro.mixin"]

    def _compute_value(self):
        ro_fifo_quants = self.filtered(
            lambda quant: quant.company_id.fifo_per_location
            and quant.product_id.cost_method == "fifo"
            and not quant.product_id.lot_valuated
        )
        # Core values a quant as a share of the product's total value, which
        # for these products is itself a FIFO walk over every location. The
        # value of a per-location quant comes from its own location's stack
        # below, so that total is not needed: leave these quants out.
        res = super(StockQuant, self - ro_fifo_quants)._compute_value()
        if not ro_fifo_quants:
            return res
        # Share a request-scoped cache across all FIFO stack lookups
        # in this batch (e.g. an Inventory Valuation report with many quants
        # for the same (product, location) pair).
        cache = self.env.context.get("fifo_stack_cache")
        if cache is None:
            cache = {}
            ro_fifo_quants = ro_fifo_quants.with_context(fifo_stack_cache=cache)
        # Walk the stacks of all the (product, location) pairs at once instead
        # of one pair per quant: a stock list by location holds thousands of
        # quants.
        for company, quants in ro_fifo_quants.grouped("company_id").items():
            ro_fifo_quants.env["product.product"].with_company(
                company
            )._l10n_ro_prime_fifo_stacks(
                {(quant.product_id.id, quant.location_id.id) for quant in quants}
            )
        # The stack of a location holds the moves of every lot together (the
        # lots are not valued apart), so walking it for each quant on its own
        # counts the oldest moves once per lot. Value the whole quantity of the
        # location once and give each quant its share, as core shares the
        # product's total value. The quantity is the one the stack is walked
        # for: all the quants at the location itself, read in one query.
        location_qty_by_pair = {}
        for company, quants in ro_fifo_quants.grouped("company_id").items():
            for product, location, quantity in (
                self.env["stock.quant"]
                .with_company(company)
                .with_context(active_test=False)
                ._read_group(
                    [
                        ("product_id", "in", quants.product_id.ids),
                        ("location_id", "in", quants.location_id.ids),
                    ],
                    ["product_id", "location_id"],
                    ["quantity:sum"],
                )
            ):
                location_qty_by_pair[(company, product, location)] = quantity
        for (company, product, location), quants in ro_fifo_quants.grouped(
            lambda q: (q.company_id, q.product_id, q.location_id)
        ).items():
            product = product.with_company(company)
            location_qty = location_qty_by_pair.get((company, product, location), 0)
            if product.uom_id.compare(location_qty, 0) <= 0:
                for quant in quants:
                    quant.value = product._run_fifo_value(
                        quant.quantity, location=location
                    )
                continue
            location_value = product._run_fifo_value(location_qty, location=location)
            for quant in quants:
                quant.value = quant.quantity * location_value / location_qty
        return res
