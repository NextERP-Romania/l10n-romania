# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import Command, models

# VAT rates of the Romanian chart with a deductible purchase tax and a 50%
# non deductible tax: ``tvad_<rate>`` and ``tva_ned_<rate>_50``.
RATES = ("21", "19", "11", "9", "5")

MODULE = "l10n_ro_nondeductible_vat"


class ResCompany(models.Model):
    _inherit = "res.company"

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
            row = row[:-2] if row.endswith("_1") else row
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

    def _l10n_ro_nd_repartition(self, nd_tax, regular, percent):
        """Repartition of a non deductible tax, from the regular tax:

        * the base on the base grid of the regular tax (row 24): a base line
          cannot be split between two grids, so the base stays deductible;
        * the deductible part (100 - ``percent``) on the VAT account and grid
          of the regular tax (4426, row 24), in the tax closing;
        * the non deductible part on the non deductible VAT expense (6352)
          and grid (row 24.2), out of the tax closing.

        The existing lines are updated in place: the journal items already
        posted keep their accounts and grids."""
        self.ensure_one()
        expense = self._l10n_ro_nd_vat_expense_account()
        regular = regular[:1]
        commands = []
        for document_type in ("invoice", "refund"):
            lines = regular.repartition_line_ids.filtered(
                lambda r, d=document_type: r.document_type == d
            )
            base = lines.filtered(lambda r: r.repartition_type == "base")[:1]
            vat = lines.filtered(lambda r: r.repartition_type == "tax")[:1]
            want = [
                {"repartition_type": "base", "tag_ids": base.tag_ids, "account": None}
            ]
            if percent < 100:
                want.append(
                    {
                        "repartition_type": "tax",
                        "factor_percent": 100 - percent,
                        "account": vat.account_id,
                        "tag_ids": vat.tag_ids,
                    }
                )
            want.append(
                {
                    "repartition_type": "tax",
                    "factor_percent": percent,
                    "account": expense,
                    "tag_ids": self._l10n_ro_nd_tag(vat.tag_ids),
                }
            )
            have = nd_tax.repartition_line_ids.filtered(
                lambda r, d=document_type: r.document_type == d
            ).sorted(lambda r: (r.repartition_type != "base", r.sequence, r.id))
            for index, vals in enumerate(want):
                values = {
                    "document_type": document_type,
                    "repartition_type": vals["repartition_type"],
                    "sequence": index,
                    "tag_ids": [Command.set(vals["tag_ids"].ids)],
                }
                if vals["repartition_type"] == "tax":
                    values.update(
                        factor_percent=vals["factor_percent"],
                        account_id=vals["account"].id,
                        use_in_tax_closing=vals["account"] != expense,
                    )
                if index < len(have):
                    commands.append(Command.update(have[index].id, values))
                else:
                    commands.append(Command.create(values))
            for line in have[len(want) :]:
                used = self.env["account.move.line"].search_count(
                    [("tax_repartition_line_id", "=", line.id)], limit=1
                )
                commands.append(
                    Command.update(
                        line.id,
                        {
                            "factor_percent": 0,
                            "account_id": False,
                            "tag_ids": [Command.clear()],
                        },
                    )
                    if used
                    else Command.delete(line.id)
                )
        nd_tax.repartition_line_ids = commands

    def _l10n_ro_nd_tax_100(self, nd_50, regular, rate):
        """100% non deductible tax of the rate: the one of the chart
        (``tva_ned_<rate>_100``) or the one created by the module before,
        else a copy of the 50% non deductible tax."""
        self.ensure_one()
        tax = self._l10n_ro_nd_ref(f"tva_ned_{rate}_100") or self._l10n_ro_nd_get(
            "account.tax", f"tva_ned_{rate}_100"
        )
        if not tax:
            # Created by the 2.0.0 setup in the ``account`` module.
            data = self.env["ir.model.data"].search(
                [
                    ("module", "=", "account"),
                    ("name", "=", f"{self.id}_l10n_ro_tva_ned_{rate}_100"),
                ],
                limit=1,
            )
            tax = self.env["account.tax"].browse(data.res_id).exists()
        if not tax:
            tax = nd_50.copy(
                {
                    "name": nd_50.name.replace("50%", "100%"),
                    "description": nd_50.description.replace("50%", "100%")
                    if nd_50.description
                    else False,
                    "invoice_label": False,
                    "fiscal_position_ids": [Command.clear()],
                }
            )
            self._l10n_ro_nd_set(tax, f"tva_ned_{rate}_100")
        tax.original_tax_ids = regular
        self._l10n_ro_nd_repartition(tax, regular, 100)
        return tax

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
        tax = collected.copy(
            {
                "name": self.env._("%(name)s Self-invoice", name=collected.name),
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

    # Setup

    def _l10n_ro_nd_situations(self):
        """Standard situations: ``(key, sequence, position key, values)``.
        The position keys: ``50``, ``100``, ``gift`` or None."""
        self.ensure_one()
        return [
            (
                "car_mixed",
                10,
                "50",
                {
                    "name": self.env._("Car with mixed use"),
                    "expense_nondeductible_percent": 50,
                    "monthly_cap": 1500,
                },
            ),
            (
                "car_business",
                20,
                None,
                {
                    "name": self.env._("Car used only for the business"),
                    "adjust_vat": False,
                    "expense_nondeductible_percent": 0,
                    "monthly_cap": 1500,
                },
            ),
            (
                "personal_use",
                30,
                "100",
                {"name": self.env._("Personal use / not related to the business")},
            ),
            (
                "consumption",
                40,
                "100",
                {"name": self.env._("Consumption for non deductible purposes")},
            ),
            (
                "inventory_loss",
                50,
                "100",
                {"name": self.env._("Inventory loss not attributable")},
            ),
            (
                "gift",
                60,
                "gift",
                {
                    "name": self.env._(
                        "Goods given free of charge above the threshold"
                    ),
                    "adjust_vat": False,
                    "self_invoice": True,
                },
            ),
            (
                "protocol",
                70,
                "100",
                {"name": self.env._("Protocol expenses above the threshold")},
            ),
            (
                "perishables",
                80,
                "100",
                {"name": self.env._("Perishables above the legal norms")},
            ),
            (
                "no_document",
                90,
                "100",
                {
                    "name": self.env._(
                        "Purchases without a compliant supporting document"
                    )
                },
            ),
        ]

    def _l10n_ro_nondeductible_setup(self):
        """Romanian non deductible situations: fiscal positions with the non
        deductible taxes of the chart, the 100% non deductible taxes, the
        self-invoice taxes, the adjustment and self-invoice journals.

        Idempotent: it runs on install, with the chart of accounts and on
        upgrade. The records it created are found again (external ids, or
        the sequence of the situations created before 19.0.2.0.1) and the
        missing ones are added; the repartition of the non deductible taxes
        is brought in line, the situations changed by the user are kept."""
        situation_obj = self.env["account.nondeductible.situation"].with_context(
            active_test=False
        )
        for company in self.filtered("chart_template"):
            nd_50 = nd_100 = self_invoice = self.env["account.tax"]
            for rate in RATES:
                regular = company._l10n_ro_nd_ref(f"tvad_{rate}")
                regular |= company._l10n_ro_nd_ref(f"tvad_{rate}_s") or regular
                tax_50 = company._l10n_ro_nd_ref(f"tva_ned_{rate}_50")
                if not regular or not tax_50:
                    continue
                tax_50.original_tax_ids = regular
                company._l10n_ro_nd_repartition(tax_50, regular, 50)
                nd_50 |= tax_50
                nd_100 |= company._l10n_ro_nd_tax_100(tax_50, regular, rate)
                collected = company._l10n_ro_nd_ref(f"tvac_{rate}")
                if collected:
                    self_invoice |= company._l10n_ro_nd_self_invoice_tax(
                        collected, regular, rate
                    )

            existing = situation_obj.search([("company_id", "=", company.id)])
            specs = company._l10n_ro_nd_situations()
            situations = {}
            for key, sequence, _pos, _vals in specs:
                situation = company._l10n_ro_nd_get(
                    situation_obj._name, f"situation_{key}"
                )
                if not situation and sequence <= 60:
                    # Created by the 2.0.0 setup, without an external id.
                    situation = existing.filtered(
                        lambda s, q=sequence: s.sequence == q
                    )[:1]
                    if situation:
                        company._l10n_ro_nd_set(situation, f"situation_{key}")
                situations[key] = situation

            positions = {}
            names = {
                "50": self.env._("Non deductible 50%"),
                "100": self.env._("Non deductible 100%"),
                "gift": self.env._("Goods given free of charge"),
            }
            taxes = {"50": nd_50, "100": nd_100, "gift": self_invoice}
            for pos_key, name in names.items():
                position = company._l10n_ro_nd_get(
                    "account.fiscal.position", f"position_{pos_key}"
                )
                if not position:
                    position = next(
                        (
                            situations[key].fiscal_position_id
                            for key, _seq, pkey, _vals in specs
                            if pkey == pos_key and situations[key].fiscal_position_id
                        ),
                        None,
                    ) or self.env["account.fiscal.position"].create(
                        {"name": name, "company_id": company.id, "auto_apply": False}
                    )
                    company._l10n_ro_nd_set(position, f"position_{pos_key}")
                # Its taxes belong to it only, so the mapping (their original
                # taxes) applies to the situations and never to the bills.
                taxes[pos_key].fiscal_position_ids = position
                positions[pos_key] = position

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
            for key, sequence, pos_key, vals in specs:
                if situations[key]:
                    continue
                values = dict(
                    vals,
                    company_id=company.id,
                    journal_id=journal.id,
                    sequence=sequence,
                    fiscal_position_id=positions[pos_key].id if pos_key else False,
                )
                if values.get("self_invoice"):
                    values.update(
                        self_invoice_journal_id=sale_journal.id,
                        self_invoice_account_id=company._l10n_ro_nd_account("7588").id,
                    )
                company._l10n_ro_nd_set(
                    situation_obj.create(values), f"situation_{key}"
                )
        return True
