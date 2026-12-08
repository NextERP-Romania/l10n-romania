# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import models


class PurchaseOrder(models.Model):
    _name = "purchase.order"
    _inherit = ["purchase.order", "l10n.ro.mixin"]

    def _compute_invoice(self):
        # The stock entries of a reception now carry their purchase line in
        # ``l10n_ro_purchase_line_id``. Entries booked before that still have
        # it in ``purchase_line_id``, so core would count them as bills of the
        # order. Keep the vendor bills and refunds only (RO companies).
        res = super()._compute_invoice()
        for order in self.filtered("is_l10n_ro_record"):
            invoices = order.invoice_ids.filtered(
                lambda move: move.is_purchase_document(include_receipts=True)
            )
            order.invoice_ids = invoices
            order.invoice_count = len(invoices)
        return res
