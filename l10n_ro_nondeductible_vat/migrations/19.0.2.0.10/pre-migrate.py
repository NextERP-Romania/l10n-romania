# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
"""Deactivate the views of the 1.x module before the update.

19.0.2 removed the views of the 1.x module (bills, journal items, taxes,
transfers, quants) with their fields, e.g. ``l10n_ro_nondeductible_percent``
on the journal items. Odoo deletes the views a module no longer has only at
the end of the update, while the modules loaded after this one validate
their views on the same forms with the stale views still in them: the
update fails with ``Field "l10n_ro_nondeductible_percent" does not exist``.
"""

import logging

_logger = logging.getLogger(__name__)

# The views of the module since 19.0.2.
VIEWS = (
    "view_account_form",
    "account_nondeductible_situation_view_form",
    "res_config_settings_view_form",
)


def migrate(cr, version):
    if not version:
        return
    cr.execute(
        """
        UPDATE ir_ui_view view
           SET active = FALSE
          FROM ir_model_data data
         WHERE data.model = 'ir.ui.view'
           AND data.res_id = view.id
           AND data.module = 'l10n_ro_nondeductible_vat'
           AND data.name NOT IN %s
           AND view.active
     RETURNING data.name
        """,
        [VIEWS],
    )
    names = [row[0] for row in cr.fetchall()]
    if names:
        _logger.info(
            "l10n_ro_nondeductible_vat: stale views deactivated: %s",
            ", ".join(sorted(names)),
        )
