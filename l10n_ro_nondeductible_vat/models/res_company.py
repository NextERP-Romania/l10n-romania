# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import logging

from odoo import Command, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

# VAT rates of the Romanian chart with a deductible purchase tax
# (``tvad_<rate>``) and a 50% non deductible tax (``tva_ned_<rate>_50``).
RATES = ("21", "19", "11", "9", "5")

MODULE = "l10n_ro_nondeductible_vat"


# Deductible purchase rows of the D300 and the row of their non deductible
# share: 24 / 25 the current rates (21%, 11%), the others the old ones.
ND_ROWS = {
    "24": "24_2",
    "25": "25_2",
    "241_1": "241_2",
    "251_1": "251_2",
    "261_1": "261_2",
}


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

    def _l10n_ro_nd_vat_tags(self, deductible_tags, tax, repartition_type="tax"):
        """Non deductible grid of the VAT (or of the base) of ``tax`` made
        non deductible by a situation: the non deductible tag of its
        deductible grid (``24_2`` for ``24``), else of the grid of the
        regular purchase tax of its rate."""
        self.ensure_one()
        nd_tags = deductible_tags.l10n_ro_nondeductible_tag_id
        if not nd_tags:
            regular = self._l10n_ro_nd_ref(f"tvad_{tax.amount:g}")
            nd_tags = regular.invoice_repartition_line_ids.filtered(
                lambda r: r.repartition_type == repartition_type
            ).tag_ids.l10n_ro_nondeductible_tag_id
        return nd_tags[:1]

    def _l10n_ro_nd_link_tags(self):
        """Deductible grids of the D300 (``ND_ROWS``) without a non
        deductible tag get the one of their row (``24_2 - VAT`` for
        ``24 - VAT``, ``24_2 - TAX BASE`` for ``24 - TAX BASE``); links set
        by hand are kept."""
        self.ensure_one()
        tag_obj = self.env["account.account.tag"]
        country = self.account_fiscal_country_id or self.env.ref("base.ro")
        tags = tag_obj.search(
            [
                ("country_id", "=", country.id),
                ("applicability", "=", "taxes"),
                ("l10n_ro_nondeductible_tag_id", "=", False),
            ]
        )
        for tag in tags:
            row, sep, label = tag.name.lstrip("+-").partition(" - ")
            if not sep or row not in ND_ROWS:
                continue
            nd_tag = tag_obj.search(
                [
                    ("name", "=", f"{ND_ROWS[row]} - {label}"),
                    ("country_id", "=", country.id),
                    ("applicability", "=", "taxes"),
                ],
                limit=1,
            )
            if nd_tag:
                tag.l10n_ro_nondeductible_tag_id = nd_tag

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

    def _l10n_ro_nd_revert_taxes(self):
        """Undo the non deductible taxes and their fiscal positions: the
        situations book the non deductible VAT with the regular taxes. The
        non deductible grids leave the ``tva_ned_*`` taxes, which are all
        archived: the ``tva_ned_<rate>_50`` taxes of the chart, the copies
        made by this module (``tva_ned_<rate>_100``, the VAT on payment
        ``tva_ic_ned_*``). The situations leave the
        fiscal positions of 50% and 100% and those are archived. Posted
        entries are not changed."""
        for company in self:
            taxes = self.env["account.tax"]
            for rate in RATES:
                taxes |= company._l10n_ro_nd_ref(f"tva_ned_{rate}_50")
                copies = company._l10n_ro_nd_get(
                    "account.tax", f"tva_ned_{rate}_100"
                ) | company._l10n_ro_nd_ref(f"tva_ned_{rate}_100")
                for share in (50, 100):
                    copies |= company._l10n_ro_nd_ref(f"tva_ic_ned_{rate}_{share}")
                copies.active = False
                taxes |= copies
            for line in taxes.repartition_line_ids:
                nd_tags = line.tag_ids.filtered(
                    lambda t: t.name.lstrip("+-").partition(" - ")[0].endswith("_2")
                )
                if nd_tags:
                    line.tag_ids -= nd_tags
            taxes.active = False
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

    def _l10n_ro_nd_archive_chart_taxes(self):
        """Archive the ``tva_ned_<rate>_50`` taxes of the chart: the
        situations book the non deductible VAT with the regular taxes. Those
        the fiscal position of a situation still maps (its legacy mode)
        stay."""
        self.ensure_one()
        taxes = self.env["account.tax"]
        for rate in RATES:
            taxes |= self._l10n_ro_nd_ref(f"tva_ned_{rate}_50")
        legacy = (
            self.env["account.nondeductible.situation"]
            .search([("company_id", "=", self.id)])
            .fiscal_position_id
        )
        taxes.filtered(
            lambda t: t.active and not (t.fiscal_position_ids & legacy)
        ).active = False

    def _l10n_ro_nondeductible_setup(self):
        """Romanian non deductible situations, the self-invoice taxes and
        their fiscal position, the adjustment and self-invoice journals.

        No non deductible taxes: the adjustment entry of a bill books the
        percent of the situation of its base back with the regular tax and
        again with the regular tax marked non deductible, whose VAT goes to
        the non deductible VAT account with row 24.2 of the D300; the D406
        gives it the non deductible SAF-T code of the regular tax.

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
            company._l10n_ro_nd_link_tags()
            if not company.l10n_ro_nondeductible_vat_account_id:
                company.l10n_ro_nondeductible_vat_account_id = (
                    company._l10n_ro_nd_vat_expense_account()
                )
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
            company._l10n_ro_nd_archive_chart_taxes()
        self._l10n_ro_nd_translate_situations()
        return True
