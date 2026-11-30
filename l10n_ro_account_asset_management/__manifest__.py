# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
{
    "name": "Romania - Fixed Assets (OCA Asset Management)",
    "summary": "Romanian depreciation rules, inventory numbers and SAF-T "
    "asset classes on the OCA asset management",
    "version": "19.0.1.0.0",
    "category": "Localization",
    "license": "AGPL-3",
    "author": "NextERP Romania,Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/l10n-romania",
    "depends": ["account_asset_management", "l10n_ro_config"],
    "data": [
        "security/ir.model.access.csv",
        "data/l10n.ro.asset.category.csv",
        "views/account_asset_views.xml",
        "wizard/l10n_ro_asset_report_wizard_views.xml",
        "report/l10n_ro_asset_report.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "development_status": "Beta",
    "maintainers": ["feketemihai"],
}
