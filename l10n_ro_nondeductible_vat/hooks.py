# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).


def post_init_hook(env):
    """Pair the deductible grids with their non-deductible counterpart when
    the chart provides them (the method comes with the Romanian accounting
    of NextERP, installed before this module), then create the standard
    non-deductible situations with the taxes of the chart mapped."""
    chart = env["account.chart.template"]
    if hasattr(chart, "_l10n_ro_configure_nondeductible_tags"):
        for company in env["res.company"].search([("l10n_ro_accounting", "=", True)]):
            chart.with_company(company)._l10n_ro_configure_nondeductible_tags(company)
    env["l10n.ro.nondeductible.situation"]._l10n_ro_create_default_situations()
