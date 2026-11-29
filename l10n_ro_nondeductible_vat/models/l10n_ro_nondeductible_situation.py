# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models

# Taxes of the Romanian chart and their non-deductible counterparts:
# ``{source xmlid: {percent: [destination xmlids, first found wins]}}``.
# Purchase tax -> collected VAT, for the goods given away free of charge above
# the legal threshold (collection treatment).
CHART_COLLECTION_MAPPING = {
    "tvad_21": ["tvac_21"],
    "tvad_21_s": ["tvac_21_s", "tvac_21"],
    "tvad_11": ["tvac_11"],
    "tvad_11_s": ["tvac_11_s", "tvac_11"],
}

CHART_TAX_MAPPING = {
    "tvad_21": {"50": ["tva_ned_21_50"], "100": ["tva_ned_21_100"]},
    "tvad_21_s": {"50": ["tva_ned_21_50"], "100": ["tva_ned_21_100"]},
    "tvad_11": {"50": ["tva_ned_11_50"], "100": ["tva_ned_11_100"]},
    "tvad_11_s": {"50": ["tva_ned_11_50"], "100": ["tva_ned_11_100"]},
    "tvaid_21": {"50": ["tva_ic_ned_21_50"], "100": ["tva_ic_ned_21_100"]},
    "tvaid_11": {"50": ["tva_ic_ned_11_50"], "100": ["tva_ic_ned_11_100"]},
}


_PERCENTS = [("0", "0%"), ("50", "50%"), ("100", "100%")]

_EXPENSE_TYPES = ("expense", "expense_depreciation", "expense_direct_cost")


class L10nRoNondeductibleSituation(models.Model):
    """What makes a purchase or a stock exit (partly) non-deductible.

    The accountant sets it up once; whoever enters a bill, a consumption or
    an inventory only picks the situation. It answers two separate questions:

    * VAT: which share of the VAT is not deducted (the non-deductible tax,
      which gives the D300 grid and the SAF-T code), and on stock whether the
      deducted VAT is adjusted or the VAT is collected;
    * expense: which share of the expense, the non-deductible VAT included,
      is not deductible for the profit tax, and on which D101 row."""

    _name = "l10n.ro.nondeductible.situation"
    _description = "Romania - Non Deductible Situation"
    _order = "sequence, id"
    _check_company_auto = True

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    vat_nondeductible_percent = fields.Selection(
        _PERCENTS,
        string="Non Deductible VAT",
        required=True,
        default="100",
        help="Share of the VAT that is not deducted. It picks the "
        "non-deductible tax in the tax mapping (D300 grids 24_2 / 25_2, "
        "SAF-T code).",
    )
    expense_nondeductible_percent = fields.Selection(
        _PERCENTS,
        string="Non Deductible Expense",
        required=True,
        default="100",
        help="Share of the expense, the non-deductible VAT booked as expense "
        "included, that is not deductible for the profit tax: it is reported "
        "on the profit tax return row below.",
    )
    stock_vat_treatment = fields.Selection(
        [
            ("adjust", "Adjust the deducted VAT (4426)"),
            ("collect", "Collect the VAT (4427)"),
        ],
        string="VAT On Stock",
        required=True,
        default="adjust",
        help="Adjust: the VAT deducted on reception is reversed (635 = 4426), "
        "e.g. a consumption for non-deductible purposes or an inventory loss. "
        "Collect: the goods are given away free of charge above the legal "
        "threshold, which is a supply: the VAT is collected (635 = 4427) and "
        "reported with the collected VAT. The tax mapping gives the sale tax.",
    )
    d101_row = fields.Selection(
        [
            ("33", "33 - Other non-deductible expenses"),
            ("27", "27 - Sponsorship"),
            ("none", "Not reported"),
        ],
        string="Profit Tax Return Row",
        required=True,
        default="33",
        help="Row of the profit tax return (D101) that receives the "
        "non-deductible expenses booked with this situation. The value the "
        "accountant types on the return wins.",
    )
    tax_mapping_ids = fields.One2many(
        "l10n.ro.nondeductible.situation.tax",
        "situation_id",
        string="Tax Mapping",
        copy=True,
    )
    note = fields.Text()

    def _map_taxes(self, taxes):
        """Non-deductible taxes for ``taxes``; taxes without a mapping stay."""
        self.ensure_one()
        result = self.env["account.tax"]
        for tax in taxes:
            mapping = self.tax_mapping_ids.filtered(lambda m, t=tax: m.tax_src_id == t)
            result |= mapping[:1].tax_dest_id or tax
        return result

    @api.model
    def _unmap_taxes(self, taxes, company):
        """Back to the regular taxes, whatever situation mapped them."""
        mappings = self.env["l10n.ro.nondeductible.situation.tax"].search(
            [("tax_dest_id", "in", taxes.ids), ("company_id", "=", company.id)]
        )
        result = self.env["account.tax"]
        for tax in taxes:
            src = mappings.filtered(lambda m, t=tax: m.tax_dest_id == t)
            result |= src[:1].tax_src_id or tax
        return result

    def action_fill_tax_mapping(self):
        """Map the purchase taxes of the Romanian chart to their
        non-deductible counterpart with the same percent, when it exists."""
        data = self.env["ir.model.data"]
        for situation in self:
            company = situation.company_id
            existing = situation.tax_mapping_ids.tax_src_id
            lines = []
            if situation.stock_vat_treatment == "collect":
                candidates = CHART_COLLECTION_MAPPING.items()
            else:
                candidates = [
                    (src, by_percent.get(situation.vat_nondeductible_percent, []))
                    for src, by_percent in CHART_TAX_MAPPING.items()
                ]
            for src_xmlid, dest_xmlids in candidates:
                src = self._chart_tax(data, company, src_xmlid)
                if not src or src in existing:
                    continue
                for dest_xmlid in dest_xmlids:
                    dest = self._chart_tax(data, company, dest_xmlid)
                    if dest:
                        lines.append(
                            (0, 0, {"tax_src_id": src.id, "tax_dest_id": dest.id})
                        )
                        break
            if lines:
                situation.tax_mapping_ids = lines
        return True

    @api.model
    def _chart_tax(self, data, company, xmlid):
        res = data.search(
            [
                ("model", "=", "account.tax"),
                ("name", "=", f"{company.id}_{xmlid}"),
            ],
            limit=1,
        )
        tax = self.env["account.tax"].browse(res.res_id).exists()
        return tax.filtered("active")

    @api.model
    def _l10n_ro_create_default_situations(self):
        """Standard situations for the Romanian companies, with the taxes of
        the chart mapped, and the non-deductible VAT expense account (635)
        when the company has none. Existing situations are left alone."""
        # (name, VAT %, expense %, VAT on stock)
        defaults = [
            ("Car with mixed use", "50", "50", "adjust"),
            ("Personal use / not related to the business", "100", "100", "adjust"),
            ("Consumption for non-deductible purposes", "100", "100", "adjust"),
            ("Inventory loss not attributable", "100", "100", "adjust"),
            ("Goods given free of charge above the threshold", "100", "100", "collect"),
        ]
        companies = self.env["res.company"].search([("l10n_ro_accounting", "=", True)])
        for company in companies:
            if not company.l10n_ro_nondeductible_account_id:
                # Expense of the non-deductible VAT: 635 (6352 when present).
                for prefix in ("6352", "635"):
                    # The account code depends on the company.
                    accounts = self.env["account.account"].with_company(company)
                    account = accounts.search(
                        [
                            ("company_ids", "in", company.id),
                            ("code", "=like", f"{prefix}%"),
                        ],
                        limit=1,
                    )
                    if account:
                        company.l10n_ro_nondeductible_account_id = account
                        break
            if self.with_context(active_test=False).search_count(
                [("company_id", "=", company.id)]
            ):
                continue
            situations = self.create(
                [
                    {
                        "name": self.env._(name),
                        "vat_nondeductible_percent": vat,
                        "expense_nondeductible_percent": expense,
                        "stock_vat_treatment": treatment,
                        "company_id": company.id,
                        "sequence": 10 * (seq + 1),
                    }
                    for seq, (name, vat, expense, treatment) in enumerate(defaults)
                ]
            )
            self._l10n_ro_self_invoice_journal(company)
            situations.action_fill_tax_mapping()
        return True

    @api.model
    def _l10n_ro_self_invoice_journal(self, company):
        journal_obj = self.env["account.journal"]
        journal = journal_obj.search(
            [
                ("company_id", "=", company.id),
                ("type", "=", "sale"),
                ("l10n_ro_self_invoice", "=", True),
            ],
            limit=1,
        ) or journal_obj.search(
            [
                ("company_id", "=", company.id),
                ("type", "=", "sale"),
                ("code", "=", "AUTOF"),
            ],
            limit=1,
        )
        if journal and not journal.l10n_ro_self_invoice:
            journal.l10n_ro_self_invoice = True
        if not journal:
            journal = journal_obj.create(
                {
                    "name": self.env._("Self-Invoices"),
                    "code": "AUTOF",
                    "type": "sale",
                    "l10n_ro_self_invoice": True,
                    "company_id": company.id,
                }
            )
        return journal

    @api.model
    def _l10n_ro_d101_expenses(self, company, date_from, date_to, row):
        """Non-deductible expenses of the period for the D101 ``row``: the
        expenses booked with a situation of that row (the non-deductible VAT
        booked as expense included), times its non-deductible expense
        percent."""
        groups = self.env["account.move.line"]._read_group(
            [
                ("company_id", "=", company.id),
                ("parent_state", "=", "posted"),
                ("date", ">=", date_from),
                ("date", "<=", date_to),
                ("account_id.account_type", "in", _EXPENSE_TYPES),
                ("l10n_ro_nondeductible_situation_id.d101_row", "=", row),
            ],
            groupby=["l10n_ro_nondeductible_situation_id"],
            aggregates=["balance:sum"],
        )
        return sum(
            (balance or 0.0) * int(situation.expense_nondeductible_percent) / 100
            for situation, balance in groups
        )


class L10nRoNondeductibleSituationTax(models.Model):
    _name = "l10n.ro.nondeductible.situation.tax"
    _description = "Romania - Non Deductible Situation Tax Mapping"
    _check_company_auto = True

    situation_id = fields.Many2one(
        "l10n.ro.nondeductible.situation", required=True, ondelete="cascade"
    )
    company_id = fields.Many2one(
        related="situation_id.company_id", store=True, index=True
    )
    tax_src_id = fields.Many2one(
        "account.tax",
        string="Regular Tax",
        required=True,
        check_company=True,
        domain=[("type_tax_use", "=", "purchase")],
    )
    tax_dest_id = fields.Many2one(
        "account.tax",
        string="Non Deductible Tax",
        required=True,
        check_company=True,
        domain=[("type_tax_use", "in", ("purchase", "sale"))],
        help="Gives the SAF-T (D406) code of the non-deductible purchase, or "
        "the collected VAT for the goods given away free of charge.",
    )

    _tax_src_unique = models.Constraint(
        "unique(situation_id, tax_src_id)",
        "A tax can be mapped only once on a situation.",
    )
