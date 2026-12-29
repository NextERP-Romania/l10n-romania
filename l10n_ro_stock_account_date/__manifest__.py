# Copyright (C) 2022 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
{
    "name": "Romania - Stock Accounting Date",
    "version": "19.0.0.5.2",
    "category": "Localization",
    "countries": ["ro"],
    "summary": "Romania - Stock Accounting Date",
    "author": "NextERP Romania,Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/l10n-romania",
    "depends": ["l10n_ro_stock_account"],
    "license": "AGPL-3",
    "data": [
        "views/stock_picking_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "l10n_ro_stock_account_date/static/src/fields/datetime_now_field.esm.js",
        ],
    },
    "demo": [
        "demo/stock_picking_date_demo.xml",
    ],
    "installable": True,
    "development_status": "Mature",
    "maintainers": ["feketemihai"],
}
