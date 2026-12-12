# Copyright (C) 2026 NextERP Romania SRL
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import SUPERUSER_ID, api

from odoo.addons.l10n_ro_vat_on_payment.hooks import reconcile_cash_basis_transition


def migrate(cr, version):
    reconcile_cash_basis_transition(api.Environment(cr, SUPERUSER_ID, {}))
