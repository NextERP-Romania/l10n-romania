# Copyright 2026 NextERP Romania SRL
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import importlib.util
import os

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestRoTermsReload(TransactionCase):
    def test_stale_unit_price_translation_is_replaced(self):
        """A database that loaded an older, broken Romanian text for the NIR
        unit price header gets the module's text back on update."""
        self.env["res.lang"]._activate_lang("ro_RO")
        view = self.env.ref(
            "l10n_ro_stock_picking_valued_report.report_delivery_document"
        )
        view.update_field_translations(
            "arch_db",
            {"ro_RO": {"<strong>Unit Price</strong>": "<strong>Pre?? Unitar</strong>"}},
        )
        self.assertIn("Pre?? Unitar", view.with_context(lang="ro_RO").arch_db)
        path = os.path.join(
            get_module_path("l10n_ro_stock_picking_valued_report"),
            "migrations",
            "19.0.0.16.2",
            "post-migrate.py",
        )
        spec = importlib.util.spec_from_file_location("ro_terms_reload", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration.migrate(self.env.cr, "19.0.0.16.1")
        view.invalidate_recordset()
        arch = view.with_context(lang="ro_RO").arch_db
        self.assertNotIn("Pre?? Unitar", arch)
        self.assertIn("Preț unitar", arch)
