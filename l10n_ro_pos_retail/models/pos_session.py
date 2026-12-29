# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import models


class PosSession(models.Model):
    _inherit = "pos.session"

    def _get_related_account_moves(self):
        """Also list the extra entries booked on the session's transfers.

        Selling from a shop kept at retail discharges the markup (378) and the
        deferred VAT (4428) in an entry of its own. That entry hangs on the
        stock move through ``l10n_ro_extra_stock_move_id``, not through the
        move's ``account_move_id`` the standard lookup follows, so without
        this the session's journal items show the cost of the goods sold but
        not the rest of their discharge.
        """
        moves = super()._get_related_account_moves()
        pickings = self.picking_ids | self._get_closed_orders().picking_ids
        return moves | pickings.move_ids.l10n_ro_extra_account_move_ids
