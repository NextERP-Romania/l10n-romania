# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import logging

from odoo import Command, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

# VAT rates of the Romanian chart with a deductible purchase tax and a 50%
# non deductible tax: ``tvad_<rate>`` and ``tva_ned_<rate>_50``.
RATES = ("21", "19", "11", "9", "5")

MODULE = "l10n_ro_nondeductible_vat"

# Rates with a 100% non deductible tax (current rates only): its D406 SAF-T
# code (350504 / 350505) is published for ``tva_ned_<rate>_100``.
FULL_RATES = ("21", "11")

# Regular purchase taxes mapped to the non deductible tax of the rate by the
# fiscal positions of the situations: ``(regular, non deductible)`` xmlid
# patterns, the VAT on payment variants to theirs when the chart has them.
ND_TAX_PAIRS = (
    ("tvad_{rate}", "tva_ned_{rate}_{share}"),
    ("tvad_{rate}_s", "tva_ned_{rate}_{share}"),
    ("tvaid_{rate}", "tva_ic_ned_{rate}_{share}"),
)


class ResCompany(models.Model):
    _inherit = "res.company"

    l10n_ro_nondeductible_vat_account_id = fields.Many2one(
        "account.account",
        string="Non Deductible VAT Account",
        check_company=True,
        help="Default account of the non deductible VAT, when neither the "
        "situation nor the account of the line give one (635 by default).",
    )

    def _l10n_ro_nd_ref(self, xmlid):
        """Tax of the chart of the company, or an empty recordset."""
        self.ensure_one()
        return (
            self.env["account.chart.template"]
            .with_company(self)
            .ref(xmlid, raise_if_not_found=False)
            or self.env["account.tax"]
        )

    def _l10n_ro_nd_account(self, code):
        self.ensure_one()
        return (
            self.env["account.account"]
            .with_company(self)
            .search(
                [("company_ids", "in", self.id), ("code", "=like", f"{code}%")],
                order="code",
                limit=1,
            )
        )

    def _l10n_ro_nd_vat_expense_account(self):
        """Expense account of the non deductible VAT: 6352, or another 635
        account of the company (e.g. 635001)."""
        self.ensure_one()
        return self._l10n_ro_nd_account("6352") or self._l10n_ro_nd_account("635")

    # Records created by the setup, found again by their external id

    def _l10n_ro_nd_xmlid(self, key):
        self.ensure_one()
        return f"{self.id}_{key}"

    def _l10n_ro_nd_get(self, model, key):
        self.ensure_one()
        data = self.env["ir.model.data"].search(
            [
                ("module", "=", MODULE),
                ("name", "=", self._l10n_ro_nd_xmlid(key)),
                ("model", "=", model),
            ],
            limit=1,
        )
        return (
            self.env[model].with_context(active_test=False).browse(data.res_id).exists()
        )

    def _l10n_ro_nd_set(self, record, key):
        self.ensure_one()
        data = self.env["ir.model.data"]
        name = self._l10n_ro_nd_xmlid(key)
        data.search(
            [("module", "=", MODULE), ("name", "=", name), ("model", "=", record._name)]
        ).unlink()
        data.create(
            {
                "module": MODULE,
                "name": name,
                "model": record._name,
                "res_id": record.id,
                "noupdate": True,
            }
        )
        return record

    # Taxes

    def _l10n_ro_nd_tag(self, deductible_tags):
        """Non deductible VAT tag of the D300 (``24_2 - VAT``) next to the
        deductible VAT tag of the regular tax (``24 - VAT``), if the tax
        report has it."""
        self.ensure_one()
        tag_obj = self.env["account.account.tag"]
        country = self.account_fiscal_country_id or self.env.ref("base.ro")
        for tag in deductible_tags:
            row, sep, label = tag.name.lstrip("+-").partition(" - ")
            if not sep:
                continue
            row = row.removesuffix("_1")
            nd_tag = tag_obj.search(
                [
                    ("name", "=", f"{row}_2 - {label}"),
                    ("country_id", "=", country.id),
                    ("applicability", "=", "taxes"),
                ],
                limit=1,
            )
            if nd_tag:
                return nd_tag
        return tag_obj

    def _l10n_ro_nd_self_invoice_tax(self, collected, regular, rate):
        """Copy of the collected VAT for the self-invoices, mapped from the
        deductible tax (the collected VAT of the chart serves the regime
        of the bills and cannot be mapped)."""
        self.ensure_one()
        data = self.env["ir.model.data"]
        name = f"{self.id}_l10n_ro_tvac_{rate}_autof"
        existing = data.search(
            [("module", "=", "account"), ("name", "=", name)], limit=1
        )
        if existing:
            return self.env["account.tax"].browse(existing.res_id)
        tax_name = self.env._("%(name)s Self-invoice", name=collected.name)
        # a database set up before the external id existed has the tax
        # already: it is taken over, a second one would break the unique name
        tax = (
            self.env["account.tax"]
            .with_context(active_test=False)
            .search(
                [
                    ("company_id", "=", self.id),
                    ("name", "=", tax_name),
                    ("type_tax_use", "=", collected.type_tax_use),
                    ("country_id", "=", collected.country_id.id),
                ],
                limit=1,
            )
        )
        if not tax:
            tax = collected.copy(
                {
                    "name": tax_name,
                    "original_tax_ids": [Command.set(regular.ids)],
                    "fiscal_position_ids": [Command.clear()],
                }
            )
        data.create(
            {
                "module": "account",
                "name": name,
                "model": "account.tax",
                "res_id": tax.id,
                "noupdate": True,
            }
        )
        return tax

    def _l10n_ro_nd_full_tax(self, rate):
        """100% non deductible tax of ``rate`` (``tva_ned_<rate>_100``):
        found by its chart external id (the one the D406 SAF-T codes are
        published for), else the copy of 19.0.2.0.1, else created from
        ``tva_ned_<rate>_50`` with the whole VAT on the non deductible VAT
        account and the non deductible grid (row 24.2). One tax per company
        and rate, under the chart external id."""
        self.ensure_one()
        key = f"tva_ned_{rate}_100"
        tax = self._l10n_ro_nd_ref(key)
        if tax:
            return tax
        half = self._l10n_ro_nd_ref(f"tva_ned_{rate}_50")
        regular = self._l10n_ro_nd_ref(f"tvad_{rate}")
        account = (
            self.l10n_ro_nondeductible_vat_account_id
            or self._l10n_ro_nd_vat_expense_account()
        )
        tax = self._l10n_ro_nd_get("account.tax", key)
        if not tax:
            if not (half and regular and account):
                return self.env["account.tax"]
            tax = half.copy(
                {
                    "name": half.name.replace("50%", "100%")
                    if "50%" in half.name
                    else f"{half.name} 100%",
                    "fiscal_position_ids": [Command.clear()],
                }
            )
        tax.active = True
        nd_tags = self._l10n_ro_nd_tag(
            regular.invoice_repartition_line_ids.filtered(
                lambda r: r.repartition_type == "tax"
            ).tag_ids
        )
        for document_type in ("invoice", "refund"):
            lines = tax.repartition_line_ids.filtered(
                lambda r, d=document_type: (
                    r.document_type == d and r.repartition_type == "tax"
                )
            )
            vals = {
                "factor_percent": 100,
                "account_id": account.id,
                "tag_ids": [Command.set(nd_tags.ids)],
                "use_in_tax_closing": False,
            }
            if lines:
                lines[0].write(vals)
                lines[1:].unlink()
            else:
                tax.repartition_line_ids = [
                    Command.create(
                        dict(
                            vals,
                            document_type=document_type,
                            repartition_type="tax",
                        )
                    )
                ]
        self.env["ir.model.data"].search(
            [("module", "=", MODULE), ("name", "=", self._l10n_ro_nd_xmlid(key))]
        ).unlink()
        self.env["ir.model.data"].create(
            {
                "module": "account",
                "name": f"{self.id}_{key}",
                "model": "account.tax",
                "res_id": tax.id,
                "noupdate": True,
            }
        )
        return tax

    @staticmethod
    def _l10n_ro_nd_valid_repartition(tax):
        """The repartition of ``tax`` passes the check of a new tax: the
        positive tax factors of the invoices and of the refunds make 100%
        each. Taxes migrated from older versions may not."""
        for lines in (
            tax.invoice_repartition_line_ids,
            tax.refund_repartition_line_ids,
        ):
            tax_lines = lines.filtered(lambda r: r.repartition_type == "tax")
            positive = sum(tax_lines.filtered(lambda r: r.factor > 0).mapped("factor"))
            if len(lines.filtered(lambda r: r.repartition_type == "base")) != 1:
                return False
            if abs(positive - 1.0) > 0.0001:
                return False
        return True

    def _l10n_ro_nd_on_payment_tax(self, rate, share):
        """Non deductible tax of a supplier with VAT on payment
        (``tva_ic_ned_<rate>_<share>``): ``tva_ned_<rate>_<share>`` with
        the exigibility and the transition account (4428) of ``tvaid_<rate>``,
        so both the deductible and the non deductible VAT follow the
        payments. The VAT on payment fiscal positions (those of
        ``tvaid_<rate>``) map ``tva_ned_<rate>_<share>`` to it. Found by its
        chart external id (the one the D406 SAF-T codes are published for),
        else created under it."""
        self.ensure_one()
        key = f"tva_ic_ned_{rate}_{share}"
        source = self._l10n_ro_nd_ref(f"tva_ned_{rate}_{share}")
        on_payment = self._l10n_ro_nd_ref(f"tvaid_{rate}")
        tax = self._l10n_ro_nd_ref(key)
        if not tax:
            if not (
                source
                and on_payment
                and on_payment.tax_exigibility == "on_payment"
                and on_payment.cash_basis_transition_account_id
            ):
                return self.env["account.tax"]
            if not self._l10n_ro_nd_valid_repartition(source):
                _logger.warning(
                    "l10n_ro_nondeductible_vat: %s (%s) has a repartition "
                    "Odoo does not accept on a new tax (tax factors not "
                    "100%%): no VAT on payment variant is created from it.",
                    source.display_name,
                    source.id,
                )
                return self.env["account.tax"]
            try:
                with self.env.cr.savepoint():
                    tax = source.copy(
                        {
                            "name": f"{on_payment.name} - {source.name}",
                            "description": source.description,
                            "tax_exigibility": "on_payment",
                            "cash_basis_transition_account_id": (
                                on_payment.cash_basis_transition_account_id.id
                            ),
                            "fiscal_position_ids": [Command.clear()],
                            "original_tax_ids": [Command.clear()],
                        }
                    )
            except ValidationError as error:
                _logger.warning(
                    "l10n_ro_nondeductible_vat: no VAT on payment variant of "
                    "%s (%s): %s",
                    source.display_name,
                    source.id,
                    error,
                )
                return self.env["account.tax"]
            self.env["ir.model.data"].create(
                {
                    "module": "account",
                    "name": f"{self.id}_{key}",
                    "model": "account.tax",
                    "res_id": tax.id,
                    "noupdate": True,
                }
            )
        tax.active = True
        positions = on_payment.fiscal_position_ids
        if positions - tax.fiscal_position_ids:
            tax.fiscal_position_ids |= positions
        if source not in tax.original_tax_ids:
            tax.original_tax_ids |= source
        return tax

    def _l10n_ro_nd_tag_taxes(self, taxes):
        """Non deductible VAT lines (the expense account, e.g. 6352) of the
        non deductible ``taxes`` without a grid get the non deductible grid
        of the D300 (``24_2 - VAT`` next to ``24 - VAT``): reported on row
        24.2. The bills keep the regular taxes (the situations book the non
        deductible VAT), so nothing is counted twice."""
        self.ensure_one()
        for tax in taxes:
            rate = f"{tax.amount:g}"
            regular = self._l10n_ro_nd_ref(f"tvad_{rate}")
            deductible_tags = (
                (tax.repartition_line_ids | regular.repartition_line_ids)
                .filtered(
                    lambda r: r.repartition_type == "tax" and r.use_in_tax_closing
                )
                .tag_ids
            )
            nd_tags = self._l10n_ro_nd_tag(deductible_tags)
            if not nd_tags:
                continue
            tax.repartition_line_ids.filtered(
                lambda r: (
                    r.repartition_type == "tax"
                    and r.account_id
                    and not r.use_in_tax_closing
                    and r.factor_percent
                    and not r.tag_ids
                )
            ).tag_ids = nd_tags

    def _l10n_ro_nd_position(self, share):
        """Fiscal position of the situations with ``share`` (50 or 100) % non
        deductible VAT: the regular purchase taxes to the non deductible tax
        of their rate. It gives the tax reported in the D406 (SAF-T code of
        the non deductible tax); the VAT booked, its accounts and the D300
        grids still come from the percent of the situation. Found again by
        its external id (an archived one comes back), the missing mappings
        are added."""
        self.ensure_one()
        key = f"position_{share}"
        position = self._l10n_ro_nd_get("account.fiscal.position", key)
        if not position:
            position = self.env["account.fiscal.position"].create(
                {
                    "name": self.env._("Non deductible VAT %(share)s%%", share=share),
                    "company_id": self.id,
                    "auto_apply": False,
                }
            )
            self._l10n_ro_nd_set(position, key)
        position.active = True
        rates = RATES if share == 50 else FULL_RATES
        nd_taxes = self.env["account.tax"]
        for rate in rates:
            for regular_key, nd_key in ND_TAX_PAIRS:
                regular = self._l10n_ro_nd_ref(regular_key.format(rate=rate))
                nd_tax = self._l10n_ro_nd_ref(nd_key.format(rate=rate, share=share))
                if not (regular and nd_tax):
                    continue
                # The non deductible tax belongs to this position only: with
                # the national positions of the chart it would replace the
                # regular tax on every bill once it maps it.
                if nd_tax.fiscal_position_ids != position:
                    # The VAT on payment position of an on payment non
                    # deductible tax stays (tva_ned -> tva_ic_ned).
                    nd_tax.fiscal_position_ids = position | (
                        nd_tax.fiscal_position_ids
                        & self._l10n_ro_nd_ref(f"tvaid_{rate}").fiscal_position_ids
                    )
                if regular not in nd_tax.original_tax_ids:
                    nd_tax.original_tax_ids |= regular
                nd_taxes |= nd_tax
        self._l10n_ro_nd_tag_taxes(nd_taxes)
        return position

    def _l10n_ro_nd_link_positions(self, positions):
        """Situations with a non deductible VAT percent of 50 or 100 and no
        fiscal position get the one of their percent."""
        self.ensure_one()
        situations = (
            self.env["account.nondeductible.situation"]
            .with_context(active_test=False)
            .search(
                [
                    ("company_id", "=", self.id),
                    ("fiscal_position_id", "=", False),
                    ("vat_treatment", "=", "nondeductible"),
                ]
            )
        )
        for situation in situations:
            position = positions.get(round(situation.vat_nondeductible_percent, 2))
            if position:
                situation.fiscal_position_id = position

    def _l10n_ro_nd_revert_taxes(self):
        """Undo the non deductible taxes of 19.0.2.0.1, which put the non
        deductible VAT on 6352 with the 24_2 grid through the taxes: the
        situations give it now. The non deductible grids leave the
        ``tva_ned_*`` taxes (back to the split of the chart), the 100% copies
        are archived and the situations leave their tax mapping. Posted
        entries are not changed."""
        for company in self:
            taxes = self.env["account.tax"]
            for rate in RATES:
                taxes |= company._l10n_ro_nd_ref(f"tva_ned_{rate}_50")
                copy = company._l10n_ro_nd_get("account.tax", f"tva_ned_{rate}_100")
                if copy:
                    copy.active = False
                    taxes |= copy
            for line in taxes.repartition_line_ids:
                nd_tags = line.tag_ids.filtered(
                    lambda t: t.name.lstrip("+-").partition(" - ")[0].endswith("_2")
                )
                if nd_tags:
                    line.tag_ids -= nd_tags
            positions = company._l10n_ro_nd_get(
                "account.fiscal.position", "position_50"
            ) | company._l10n_ro_nd_get("account.fiscal.position", "position_100")
            if positions:
                self.env["account.nondeductible.situation"].with_context(
                    active_test=False
                ).search(
                    [
                        ("company_id", "=", company.id),
                        ("fiscal_position_id", "in", positions.ids),
                    ]
                ).write({"fiscal_position_id": False})
                positions.active = False

    # Setup

    def _l10n_ro_nd_situations(self):
        """Standard situations: ``(key, sequence, values)``."""
        self.ensure_one()
        full = {
            "vat_treatment": "nondeductible",
            "vat_nondeductible_percent": 100,
            "expense_treatment": "limited",
            "expense_nondeductible_percent": 100,
        }
        return [
            (
                "car_mixed",
                10,
                {
                    "name": self.env._("Car with mixed use"),
                    "vat_treatment": "nondeductible",
                    "vat_nondeductible_percent": 50,
                    "expense_treatment": "limited",
                    "expense_nondeductible_percent": 50,
                    "monthly_cap": 1500,
                },
            ),
            (
                "car_business",
                20,
                {
                    "name": self.env._("Car used only for the business"),
                    "vat_treatment": "deductible",
                    "expense_treatment": "limited",
                    "expense_nondeductible_percent": 0,
                    "monthly_cap": 1500,
                },
            ),
            (
                "personal_use",
                30,
                dict(
                    full,
                    name=self.env._("Personal use / not related to the business"),
                    monthly_cap=1500,
                ),
            ),
            (
                "consumption",
                40,
                dict(full, name=self.env._("Consumption for non deductible purposes")),
            ),
            (
                "inventory_loss",
                50,
                dict(full, name=self.env._("Inventory loss not attributable")),
            ),
            (
                "gift",
                60,
                {
                    "name": self.env._(
                        "Goods given free of charge above the threshold"
                    ),
                    "vat_treatment": "self_invoice",
                    "expense_treatment": "limited",
                    "expense_nondeductible_percent": 100,
                },
            ),
            (
                "protocol",
                70,
                dict(full, name=self.env._("Protocol expenses above the threshold")),
            ),
            (
                "perishables",
                80,
                dict(full, name=self.env._("Perishables above the legal norms")),
            ),
            (
                "no_document",
                90,
                dict(
                    full,
                    name=self.env._(
                        "Purchases without a compliant supporting document"
                    ),
                ),
            ),
            (
                "exempt_no_deduction",
                100,
                {
                    "name": self.env._(
                        "Purchases for exempt supplies without deduction right"
                    ),
                    "vat_treatment": "nondeductible",
                    "vat_nondeductible_percent": 100,
                    # The expense is deductible, so is its non deductible VAT.
                    "expense_treatment": "deductible",
                    "expense_nondeductible_percent": 0,
                    "vat_expense_treatment": "expense",
                },
            ),
        ]

    def _l10n_ro_nd_translate_situations(self):
        """Names of the standard situations in the installed languages.

        The setup runs in English (install, chart of accounts, upgrade), so
        the situations only got their English name and showed it in a
        Romanian interface. The translation of each installed language is
        added while the name is still the standard one (not renamed by the
        user) and not translated yet."""
        langs = [
            code
            for code, _name in self.env["res.lang"].get_installed()
            if code != "en_US"
        ]
        if not langs:
            return
        model = "account.nondeductible.situation"
        for company in self.filtered("chart_template"):
            sources = {
                key: vals["name"]
                for key, _seq, vals in company.with_context(
                    lang="en_US"
                )._l10n_ro_nd_situations()
            }
            for lang in langs:
                for key, _seq, vals in company.with_context(
                    lang=lang
                )._l10n_ro_nd_situations():
                    situation = company._l10n_ro_nd_get(model, f"situation_{key}")
                    source = sources[key]
                    if (
                        not situation
                        or vals["name"] == source
                        or situation.with_context(lang="en_US").name != source
                        or situation.with_context(lang=lang).name != source
                    ):
                        continue
                    situation.update_field_translations("name", {lang: vals["name"]})

    def _l10n_ro_nd_self_invoice_journal(self, journal):
        """Configure the self-invoice journal of the company.

        The Romanian self-invoicing fields of the journal come with the
        Romanian accounting (``l10n_ro_sequence_type`` and
        ``l10n_ro_partner_id``, defined by ``l10n_ro_accounting`` and by
        ``l10n_ro_edi_autoinvoice``): when installed, the journal numbers
        self-invoices (Customer Auto Invoicing) issued to the company itself.
        The numbering decision of the journal (series and range of the year)
        is added through ``_l10n_ro_ensure_numbering_decision`` when a module
        provides it. Idempotent: only the missing values are written."""
        self.ensure_one()
        vals = {}
        if (
            "l10n_ro_sequence_type" in journal._fields
            and journal.l10n_ro_sequence_type != "autoinv1"
        ):
            vals["l10n_ro_sequence_type"] = "autoinv1"
        if "l10n_ro_partner_id" in journal._fields and not journal.l10n_ro_partner_id:
            vals["l10n_ro_partner_id"] = self.partner_id.id
        if vals:
            try:
                with self.env.cr.savepoint():
                    journal.write(vals)
            except UserError as error:
                # Journal with posted entries locked by the self-invoicing
                # module: left as it is, to be changed by hand.
                _logger.warning(
                    "Self-invoice journal %s not configured: %s",
                    journal.display_name,
                    error,
                )
        if hasattr(journal, "_l10n_ro_ensure_numbering_decision"):
            journal._l10n_ro_ensure_numbering_decision()
        return True

    def _l10n_ro_nondeductible_setup(self):
        """Romanian non deductible situations, the self-invoice taxes and
        their fiscal position, the adjustment and self-invoice journals, the
        100% non deductible taxes and the fiscal positions of the 50% and
        100% situations (regular purchase taxes to the non deductible ones).

        The non deductible VAT booked is given by the percent of the
        situation on the regular taxes of the bill; the fiscal position of
        the situation gives the tax it is reported with in the D406 (SAF-T
        code of the non deductible tax), see
        ``account.move.line._l10n_ro_saft_tax_map``.

        Idempotent: it runs on install, with the chart of accounts and on
        upgrade. The records it created are found again (external ids, or
        the sequence of the situations created before 19.0.2.0.1) and the
        missing ones are added; the situations changed by the user are kept,
        those of 19.0.2.0.0 get their non deductible VAT percent."""
        situation_obj = self.env["account.nondeductible.situation"].with_context(
            active_test=False
        )
        for company in self.filtered("chart_template"):
            self_invoice = self.env["account.tax"]
            for rate in RATES:
                regular = company._l10n_ro_nd_ref(f"tvad_{rate}")
                regular |= company._l10n_ro_nd_ref(f"tvad_{rate}_s") or regular
                collected = company._l10n_ro_nd_ref(f"tvac_{rate}")
                if regular and collected:
                    self_invoice |= company._l10n_ro_nd_self_invoice_tax(
                        collected, regular, rate
                    )
            position = company._l10n_ro_nd_get(
                "account.fiscal.position", "position_gift"
            )
            if not position:
                position = self.env["account.fiscal.position"].create(
                    {
                        "name": self.env._("Goods given free of charge"),
                        "company_id": company.id,
                        "auto_apply": False,
                    }
                )
                company._l10n_ro_nd_set(position, "position_gift")
            # Its taxes belong to it only, so the mapping (their original
            # taxes) applies to the self-invoices and never to the bills.
            self_invoice.fiscal_position_ids = position

            journal_obj = self.env["account.journal"]
            journal = journal_obj.search(
                [("company_id", "=", company.id), ("code", "=", "NDED")], limit=1
            ) or journal_obj.create(
                {
                    "name": self.env._("Non deductible adjustments"),
                    "code": "NDED",
                    "type": "general",
                    "company_id": company.id,
                }
            )
            sale_journal = journal_obj.search(
                [("company_id", "=", company.id), ("code", "=", "AUTOF")], limit=1
            ) or journal_obj.create(
                {
                    "name": self.env._("Self-invoices"),
                    "code": "AUTOF",
                    "type": "sale",
                    "company_id": company.id,
                }
            )
            company._l10n_ro_nd_self_invoice_journal(sale_journal)
            if not company.l10n_ro_nondeductible_vat_account_id:
                company.l10n_ro_nondeductible_vat_account_id = (
                    company._l10n_ro_nd_vat_expense_account()
                )
            full_taxes = self.env["account.tax"]
            for rate in FULL_RATES:
                full_taxes |= company._l10n_ro_nd_full_tax(rate)
            for rate in RATES:
                company._l10n_ro_nd_on_payment_tax(rate, 50)
            for rate in FULL_RATES:
                company._l10n_ro_nd_on_payment_tax(rate, 100)
            positions = {
                share: company._l10n_ro_nd_position(share) for share in (50, 100)
            }
            existing = situation_obj.search([("company_id", "=", company.id)])
            for key, sequence, vals in company._l10n_ro_nd_situations():
                xmlid = f"situation_{key}"
                situation = company._l10n_ro_nd_get(situation_obj._name, xmlid)
                if not situation and sequence <= 60:
                    # Created by the 19.0.2.0.0 setup, without an external id.
                    situation = existing.filtered(
                        lambda s, q=sequence: s.sequence == q
                    )[:1]
                if situation:
                    if situation.vat_treatment == "nondeductible" and not (
                        situation.vat_nondeductible_percent
                    ):
                        situation.vat_nondeductible_percent = vals.get(
                            "vat_nondeductible_percent", 0
                        )
                    company._l10n_ro_nd_set(situation, xmlid)
                    continue
                values = dict(
                    vals,
                    company_id=company.id,
                    journal_id=journal.id,
                    sequence=sequence,
                )
                if values.get("vat_treatment") == "self_invoice":
                    values.update(
                        fiscal_position_id=position.id,
                        self_invoice_journal_id=sale_journal.id,
                        self_invoice_account_id=company._l10n_ro_nd_account("7588").id,
                    )
                company._l10n_ro_nd_set(situation_obj.create(values), xmlid)
            company._l10n_ro_nd_link_positions(positions)
            if full_taxes:
                company._l10n_ro_nd_link_saft_codes()
        self._l10n_ro_nd_translate_situations()
        return True

    def _l10n_ro_nd_link_saft_codes(self):
        """Link the non deductible taxes to the D406 SAF-T codes published
        for their chart templates, when the D406 codes are installed (Romanian
        enterprise localization); links set by hand are kept."""
        model = self.env.get("l10n.ro.anaf.tax.code")
        if model is None or not hasattr(model, "_apply_default_links"):
            return
        model.sudo().search(
            [("declaration_ids.name", "=ilike", "d406")]
        )._apply_default_links()
