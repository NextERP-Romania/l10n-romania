# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import logging

from odoo.tools.sql import column_exists, table_exists

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Bills and invoices exchanged with ANAF before Odoo 19 keep their SPV
    index in ``l10n_ro_edi_transaction`` and the download id in
    ``l10n_ro_edi_download``. The standard synchronization only knows
    ``l10n_ro_edi_index`` and the e-Factura documents, so it did not recognise
    them and imported the same bill again. Copy the index over and give the
    received bills the validated document the standard import would have made.
    """
    if not table_exists(cr, "l10n_ro_edi_document") or not column_exists(
        cr, "account_move", "l10n_ro_edi_index"
    ):
        return

    cr.execute(
        """
        UPDATE account_move
           SET l10n_ro_edi_index = l10n_ro_edi_transaction
         WHERE l10n_ro_edi_transaction IS NOT NULL
           AND l10n_ro_edi_transaction != ''
           AND (l10n_ro_edi_index IS NULL OR l10n_ro_edi_index = '')
        """
    )
    _logger.info("SPV index copied on %s moves", cr.rowcount)

    cr.execute(
        """
        WITH bills AS (
            SELECT am.id, am.l10n_ro_edi_download, am.create_date,
                   am.create_uid, am.write_uid
              FROM account_move am
             WHERE am.move_type IN ('in_invoice', 'in_refund')
               AND am.l10n_ro_edi_index IS NOT NULL
               AND am.l10n_ro_edi_index != ''
               AND NOT EXISTS (
                   SELECT 1 FROM l10n_ro_edi_document d
                    WHERE d.invoice_id = am.id
               )
        ), docs AS (
            INSERT INTO l10n_ro_edi_document (
                invoice_id, state, key_download, datetime,
                create_date, write_date, create_uid, write_uid
            )
            SELECT id, 'invoice_validated', NULLIF(l10n_ro_edi_download, ''),
                   create_date, create_date, create_date, create_uid, write_uid
              FROM bills
            RETURNING invoice_id
        )
        UPDATE account_move am
           SET l10n_ro_edi_state = 'invoice_validated'
          FROM docs
         WHERE am.id = docs.invoice_id
        """
    )
    _logger.info("Validated e-Factura document added on %s bills", cr.rowcount)
