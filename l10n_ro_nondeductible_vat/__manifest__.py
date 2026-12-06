# Copyright (C) 2021 Dakai Soft SRL
# Copyright (C) 2021 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
{
    "name": "Romania - Nondeductible VAT",
    "category": "Localization",
    "summary": "Romanian non deductible situations on the bills and stock",
    "license": "AGPL-3",
    "version": "19.0.2.0.1",
    "depends": [
        "account_nondeductible_invoice",
        "account_nondeductible_stock",
        "l10n_ro_stock_account",
    ],
    "author": "Dakai Soft SRL,NextERP Romania,Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/l10n-romania",
    "post_init_hook": "post_init_hook",
    "installable": True,
    "development_status": "Beta",
    "maintainers": ["adrian-dks", "feketemihai"],
}
