# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The non-deductible expense percent is new: the existing situations get
    the percent of their VAT (a car with mixed use: 50% / 50%). The companies
    without a non-deductible VAT expense account get 635."""
    if not version:
        return
    cr.execute(
        """
        UPDATE l10n_ro_nondeductible_situation
           SET expense_nondeductible_percent = vat_nondeductible_percent
        """
    )
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["l10n.ro.nondeductible.situation"]._l10n_ro_create_default_situations()
