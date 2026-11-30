# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import Command, models

# VAT rates of the Romanian chart with a deductible purchase tax and a 50%
# non deductible tax: ``tvad_<rate>`` and ``tva_ned_<rate>_50``.
RATES = ("21", "19", "11", "9", "5")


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

    def _l10n_ro_nd_position(self, name, taxes):
        """Fiscal position of the situations: its taxes belong to it only,
        so the mapping (their original taxes) applies to the situations
        and never to the bills."""
        self.ensure_one()
        position = self.env["account.fiscal.position"].create(
            {"name": name, "company_id": self.id, "auto_apply": False}
        )
        for tax in taxes:
            tax.fiscal_position_ids = position
        return position

    def _l10n_ro_nd_tax_100(self, nd_50, regular, rate):
        """Copy of the 50% non deductible tax with the whole VAT on the non
        deductible VAT expense account (6352), the base on the same grid."""
        self.ensure_one()
        data = self.env["ir.model.data"]
        name = f"{self.id}_l10n_ro_tva_ned_{rate}_100"
        existing = data.search(
            [("module", "=", "account"), ("name", "=", name)], limit=1
        )
        if existing:
            return self.env["account.tax"].browse(existing.res_id)
        expense = self._l10n_ro_nd_account("6352")

        def lines(document_type):
            base = nd_50.repartition_line_ids.filtered(
                lambda r: r.document_type == document_type
                and r.repartition_type == "base"
            )
            return [
                Command.create(
                    {
                        "document_type": document_type,
                        "repartition_type": "base",
                        "tag_ids": [Command.set(base.tag_ids.ids)],
                    }
                ),
                Command.create(
                    {
                        "document_type": document_type,
                        "repartition_type": "tax",
                        "factor_percent": 100,
                        "account_id": expense.id,
                    }
                ),
            ]

        tax = nd_50.copy(
            {
                "name": nd_50.name.replace("50%", "100%"),
                "description": nd_50.description.replace("50%", "100%")
                if nd_50.description
                else False,
                "invoice_label": False,
                "repartition_line_ids": [Command.clear()]
                + lines("invoice")
                + lines("refund"),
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

    def _l10n_ro_nondeductible_setup(self):
        """Romanian non deductible situations: fiscal positions with the non
        deductible taxes of the chart, the 100% non deductible taxes, the
        self-invoice taxes, the adjustment and self-invoice journals.
        Companies with situations are left alone."""
        situation_obj = self.env["account.nondeductible.situation"].with_context(
            active_test=False
        )
        for company in self:
            if not company.chart_template or situation_obj.search_count(
                [("company_id", "=", company.id)], limit=1
            ):
                continue
            nd_50 = nd_100 = self_invoice = self.env["account.tax"]
            for rate in RATES:
                regular = company._l10n_ro_nd_ref(f"tvad_{rate}")
                regular |= company._l10n_ro_nd_ref(f"tvad_{rate}_s") or regular
                tax_50 = company._l10n_ro_nd_ref(f"tva_ned_{rate}_50")
                if not regular or not tax_50:
                    continue
                tax_50.original_tax_ids = regular
                nd_50 |= tax_50
                nd_100 |= company._l10n_ro_nd_tax_100(tax_50, regular, rate)
                collected = company._l10n_ro_nd_ref(f"tvac_{rate}")
                if collected:
                    self_invoice |= company._l10n_ro_nd_self_invoice_tax(
                        collected, regular, rate
                    )
            position_50 = company._l10n_ro_nd_position(
                self.env._("Non deductible 50%"), nd_50
            )
            position_100 = company._l10n_ro_nd_position(
                self.env._("Non deductible 100%"), nd_100
            )
            position_gift = company._l10n_ro_nd_position(
                self.env._("Goods given free of charge"), self_invoice
            )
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
            common = {"company_id": company.id, "journal_id": journal.id}
            situation_obj.create(
                [
                    dict(
                        common,
                        name=self.env._("Car with mixed use"),
                        sequence=10,
                        fiscal_position_id=position_50.id,
                        expense_nondeductible_percent=50,
                        monthly_cap=1500,
                    ),
                    dict(
                        common,
                        name=self.env._("Car used only for the business"),
                        sequence=20,
                        adjust_vat=False,
                        expense_nondeductible_percent=0,
                        monthly_cap=1500,
                    ),
                    dict(
                        common,
                        name=self.env._("Personal use / not related to the business"),
                        sequence=30,
                        fiscal_position_id=position_100.id,
                    ),
                    dict(
                        common,
                        name=self.env._("Consumption for non deductible purposes"),
                        sequence=40,
                        fiscal_position_id=position_100.id,
                    ),
                    dict(
                        common,
                        name=self.env._("Inventory loss not attributable"),
                        sequence=50,
                        fiscal_position_id=position_100.id,
                    ),
                    dict(
                        common,
                        name=self.env._(
                            "Goods given free of charge above the threshold"
                        ),
                        sequence=60,
                        adjust_vat=False,
                        self_invoice=True,
                        self_invoice_journal_id=sale_journal.id,
                        self_invoice_account_id=company._l10n_ro_nd_account("7588").id,
                        fiscal_position_id=position_gift.id,
                    ),
                ]
            )
        return True
