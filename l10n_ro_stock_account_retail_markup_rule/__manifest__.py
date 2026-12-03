# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
{
    "name": "Romania - Retail Minimum Markup Rules",
    "version": "19.0.1.0.0",
    "category": "Localization",
    "countries": ["ro"],
    "summary": "Romania - Minimum markup rules per zone, supplier, category "
    "and product, with shelf price proposals on receipts",
    "author": "NextERP Romania,Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/l10n-romania",
    "depends": [
        "mail",
        "l10n_ro_stock_account_retail_price_change",
    ],
    "license": "AGPL-3",
    "data": [
        "security/ir.model.access.csv",
        "views/retail_zone_view.xml",
        "views/retail_markup_rule_view.xml",
        "views/retail_markup_proposal_view.xml",
        "views/stock_warehouse_view.xml",
        "views/menus.xml",
    ],
    "installable": True,
    "auto_install": False,
    "development_status": "Beta",
    "maintainers": ["feketemihai"],
}
