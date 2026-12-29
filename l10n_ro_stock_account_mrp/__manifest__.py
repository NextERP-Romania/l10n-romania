# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
{
    "name": "Romania - Stock Accounting MRP",
    "category": "Localization",
    "countries": ["ro"],
    "summary": "Romania - Stock Accounting for manufacturing",
    "depends": [
        "l10n_ro_stock_account",
        "mrp_account",
        "sale_mrp",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/mrp_production_views.xml",
        "views/mrp_workcenter_views.xml",
        "views/product_category_views.xml",
        "views/res_config_settings_views.xml",
        "views/stock_warehouse_views.xml",
        "wizard/price_difference_allocation_views.xml",
    ],
    "pre_init_hook": "pre_init_hook",
    "license": "AGPL-3",
    "version": "19.0.1.4.0",
    "author": "NextERP Romania,Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/l10n-romania",
    "installable": True,
    "development_status": "Mature",
    "maintainers": ["feketemihai"],
}
