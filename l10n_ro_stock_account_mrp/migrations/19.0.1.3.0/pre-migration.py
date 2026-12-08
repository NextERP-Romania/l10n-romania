# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo.addons.l10n_ro_stock_account_mrp.hooks import pre_init_hook


def migrate(cr, version):
    if not version:
        return
    from odoo import SUPERUSER_ID, api

    pre_init_hook(api.Environment(cr, SUPERUSER_ID, {}))
