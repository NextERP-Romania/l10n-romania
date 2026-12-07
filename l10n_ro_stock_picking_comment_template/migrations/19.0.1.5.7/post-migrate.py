# Copyright 2026 NextERP Romania SRL
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Reload the Romanian texts of the module.

A module update keeps the translations already in the database, so a text
that was corrected in the module (an encoding error, a heading removed from
the reception comment) still shows its old Romanian value on databases that
loaded the module before. The module's own Romanian terms are reloaded over
them.
"""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    if env["res.lang"].search_count([("code", "=", "ro_RO")]):
        env["ir.module.module"]._load_module_terms(
            ["l10n_ro_stock_picking_comment_template"], ["ro_RO"], overwrite=True
        )
