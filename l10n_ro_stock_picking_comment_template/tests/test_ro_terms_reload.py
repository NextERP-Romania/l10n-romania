# Copyright 2026 NextERP Romania SRL
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import importlib.util
import os

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestRoTermsReload(TransactionCase):
    def test_stale_reception_comment_is_replaced(self):
        """A database that kept an older Romanian reception comment (with its
        own "Notă de Intrare si Recepție" heading, a second title on the NIR)
        gets the module's text back on update."""
        self.env["res.lang"]._activate_lang("ro_RO")
        comment = self.env.ref(
            "l10n_ro_stock_picking_comment_template.l10n_ro_picking_in_up"
        )
        comment.with_context(
            lang="ro_RO"
        ).text = "<h4>Notă de Intrare si Recepție</h4><span>Subsemnații</span>"
        path = os.path.join(
            get_module_path("l10n_ro_stock_picking_comment_template"),
            "migrations",
            "19.0.1.5.7",
            "post-migrate.py",
        )
        spec = importlib.util.spec_from_file_location("ro_terms_reload", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration.migrate(self.env.cr, "19.0.1.5.6")
        comment.invalidate_recordset()
        text = comment.with_context(lang="ro_RO").text
        self.assertNotIn("Notă de Intrare si Recepție", text)
        self.assertIn("Subsemnații, membrii ai comisiei de recepție", text)
