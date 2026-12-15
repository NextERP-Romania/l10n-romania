# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    def _synchronize_quant(
        self, quantity, location, action="available", in_date=False, **quants_value
    ):
        # With FIFO per location a transfer puts the goods on the destination
        # stack as a new layer, dated as the transfer. Core carries the date
        # of the source quant over, which would make the FIFO removal
        # strategy reserve the goods as older than their layer: date the quant
        # as the layer instead, so that reservation and valuation agree.
        if (
            action == "available"
            and location == self.location_dest_id
            and self.product_id.uom_id.compare(quantity, 0) > 0
            and self.move_id
            and self.move_id._l10n_ro_is_fifo_transfer()
        ):
            in_date = fields.Datetime.now()
        return super()._synchronize_quant(
            quantity, location, action=action, in_date=in_date, **quants_value
        )
