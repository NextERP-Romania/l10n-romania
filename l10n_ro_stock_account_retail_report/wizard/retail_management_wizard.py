# Copyright (C) 2026 NextERP Romania
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

# A shop kept at shelf price reads every figure from the retail markup
# ledger of `l10n_ro_stock_account_retail`, so the report says what is on
# 371/378/4428 and does not recompute anything from today's pricelist. Price
# change minutes are ledger rows too (origin "price_change"), which is why the
# price change module is not needed here.
#
# A shop kept at cost has no such ledger: its report is read from the value
# of the stock moves that entered or left its locations, which is what its
# stock accounts carry. The paper is the same, the figures are at cost.
REPORT = "l10n_ro_stock_account_retail_report.action_report_retail_management"

ENTRY_KINDS = (
    "opening",
    "reception",
    "transfer_in",
    "customer_return",
    "pos_return",
    "inventory_gain",
    "price_increase",
    "correction_in",
)


class StockRetailManagementWizard(models.TransientModel):
    _name = "l10n.ro.stock.retail.management.wizard"
    _description = "Retail Management Report (14-3-14)"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    warehouse_id = fields.Many2one(
        "stock.warehouse",
        string="Shop",
        required=True,
        domain="[('company_id', '=', company_id)]",
    )
    date_from = fields.Date(required=True, default=fields.Date.context_today)
    date_to = fields.Date(required=True, default=fields.Date.context_today)
    valuation = fields.Selection(
        [("retail", "Shelf price"), ("cost", "Cost")],
        compute="_compute_valuation",
        help="A shop with retail locations is reported at shelf price, VAT "
        "included, from the retail markup ledger; any other shop at cost, "
        "from the value of its stock moves.",
    )

    @api.depends("warehouse_id", "company_id")
    def _compute_valuation(self):
        for wizard in self:
            retail = wizard.warehouse_id and self._retail_locations(
                wizard.company_id, wizard.warehouse_id
            )
            wizard.valuation = "retail" if retail else "cost"

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for wizard in self:
            if wizard.date_from > wizard.date_to:
                raise UserError(self.env._("The start date is after the end date."))

    def action_print(self):
        self.ensure_one()
        return self.env.ref(REPORT).report_action(self)

    # ------------------------------------------------------------------
    def _retail_locations(self, company, warehouse=None):
        domain = [("usage", "=", "internal"), ("company_id", "=", company.id)]
        if warehouse:
            domain.append(("warehouse_id", "=", warehouse.id))
        domain.append(("l10n_ro_retail", "=", True))
        return self.env["stock.location"].sudo().search(domain)

    def _ledger_lines(self):
        """The ledger rows of the shop up to the end date, with their document."""
        self.env["l10n.ro.retail.markup.line"].flush_model()
        # The till's session is on the picking only with point_of_sale
        # installed; without it no row is a POS sale.
        picking = self.env["stock.picking"]
        pos_session = (
            SQL("sp.pos_session_id")
            if "pos_session_id" in picking._fields
            else SQL("NULL")
        )
        pos_order = (
            SQL("sp.pos_order_id") if "pos_order_id" in picking._fields else SQL("NULL")
        )
        self.env.cr.execute(
            SQL(
                """
            SELECT ml.date, ml.origin_type, ml.reference, ml.quantity,
                   ml.cost, ml.markup, ml.vat,
                   COALESCE(ml.cost, 0) + COALESCE(ml.markup, 0)
                       + COALESCE(ml.vat, 0) AS retail_value,
                   sp.id AS picking_id, sp.name AS picking_name,
                   spt.code AS picking_code, %s AS pos_session_id,
                   %s AS pos_order_id,
                   rp.name AS partner_name, src.usage AS src_usage,
                   dst.usage AS dst_usage
              FROM l10n_ro_retail_markup_line ml
              LEFT JOIN stock_move sm ON sm.id = ml.move_id
              LEFT JOIN stock_picking sp ON sp.id = sm.picking_id
              LEFT JOIN stock_picking_type spt ON spt.id = sp.picking_type_id
              LEFT JOIN res_partner rp ON rp.id = sp.partner_id
              LEFT JOIN stock_location src ON src.id = sm.location_id
              LEFT JOIN stock_location dst ON dst.id = sm.location_dest_id
             WHERE ml.warehouse_id = %s AND ml.company_id = %s AND ml.date <= %s
             ORDER BY ml.date, ml.id
                """,
                pos_session,
                pos_order,
                self.warehouse_id.id,
                self.company_id.id,
                self.date_to,
            )
        )
        return self.env.cr.dictfetchall()

    @staticmethod
    def _classify(row):
        """Which line of the report a ledger row belongs to.

        The sign of the shelf value decides entry or exit; the document
        decides the kind. Returns ``(kind, document key, document label)``.
        """
        value = row["retail_value"]
        qty = row["quantity"] or 0.0
        origin = row["origin_type"]
        ref = row["reference"] or ""
        if origin == "opening":
            return "opening", ("opening", ref), ref
        if origin == "price_change":
            kind = "price_increase" if value >= 0 else "price_decrease"
            return kind, (kind, ref), ref
        if origin != "move":
            kind = "correction_in" if value >= 0 else "correction_out"
            return kind, (kind, origin, ref), ref
        label = row["picking_name"] or ref
        if row["pos_session_id"]:
            if qty < 0:
                # One line per session, as one Z report closes it; the label
                # is the session's name, read once the documents are known.
                session = row["pos_session_id"]
                return "pos_sale", ("pos_sale", session), str(session)
            return "pos_return", ("pos_return", label), label
        code = row["picking_code"]
        if code == "incoming":
            kind = "reception" if qty > 0 else "supplier_return"
        elif code == "outgoing":
            kind = "customer_return" if qty > 0 else "delivery"
        elif code == "internal" or "transit" in (row["src_usage"], row["dst_usage"]):
            kind = "transfer_in" if qty > 0 else "transfer_out"
        elif "inventory" in (row["src_usage"], row["dst_usage"]):
            kind = "inventory_gain" if qty > 0 else "inventory_loss"
        else:
            kind = "correction_in" if value >= 0 else "correction_out"
        return kind, (kind, label), label

    def _kind_labels(self):
        return {
            "opening": self.env._("Retail opening balance"),
            "reception": self.env._("Reception (NIR)"),
            "transfer_in": self.env._("Transfer in"),
            "customer_return": self.env._("Customer return"),
            "pos_return": self.env._("POS refund"),
            "inventory_gain": self.env._("Inventory surplus"),
            "price_increase": self.env._("Price increase (PV)"),
            "correction_in": self.env._("Value correction"),
            "pos_sale": self.env._("POS sales (Z report)"),
            "pos_services": self.env._("POS services and non-stock items"),
            "pos_promotion": self.env._("POS discount (promotions)"),
            "pos_discount": self.env._("POS discount (manual)"),
            "pos_combo": self.env._("POS combo products unloaded"),
            "delivery": self.env._("Delivery"),
            "transfer_out": self.env._("Transfer out"),
            "supplier_return": self.env._("Return to supplier"),
            "inventory_loss": self.env._("Inventory shortage"),
            "price_decrease": self.env._("Price decrease (PV)"),
            "correction_out": self.env._("Value correction"),
        }

    def _report_data(self):
        """Everything the paper prints, computed once."""
        self.ensure_one()
        if self.valuation == "cost":
            return self._cost_report_data()
        currency = self.company_id.currency_id
        opening = 0.0
        documents = {}
        closing_split = defaultdict(float)
        for row in self._ledger_lines():
            for col in ("cost", "markup", "vat"):
                closing_split[col] += row[col] or 0.0
            if row["date"] < self.date_from:
                opening += row["retail_value"]
                continue
            kind, key, label = self._classify(row)
            doc = documents.setdefault(
                key,
                {
                    "kind": kind,
                    "date": row["date"],
                    "document": label,
                    "partner": row["partner_name"] or "",
                    "amount": 0.0,
                    "pos_session": row["pos_session_id"],
                    "pos_orders": set(),
                    "session_pickings": False,
                },
            )
            doc["date"] = max(doc["date"], row["date"])
            doc["amount"] += row["retail_value"]
            if row["pos_order_id"]:
                doc["pos_orders"].add(row["pos_order_id"])
            elif row["pos_session_id"]:
                # stock moved at closing: one transfer for the whole session
                doc["session_pickings"] = True

        labels = self._kind_labels()
        entries, exits = [], []
        for doc in sorted(documents.values(), key=lambda d: (d["date"], d["document"])):
            session_id = doc.pop("pos_session")
            orders = doc.pop("pos_orders")
            session_pickings = doc.pop("session_pickings")
            if currency.is_zero(doc["amount"]):
                continue
            doc["label"] = labels[doc["kind"]]
            if doc["kind"] in ENTRY_KINDS:
                entries.append(doc)
                continue
            doc["amount"] = -doc["amount"]
            if doc["kind"] == "pos_sale":
                exits.extend(
                    self._pos_sale_lines(
                        doc, session_id, orders, session_pickings, labels
                    )
                )
            else:
                exits.append(doc)
        total_in = sum(d["amount"] for d in entries)
        total_out = sum(d["amount"] for d in exits)
        closing = opening + total_in - total_out
        ledger_closing = sum(closing_split.values())
        return {
            "opening": currency.round(opening),
            "entries": entries,
            "exits": exits,
            "total_in": currency.round(total_in),
            "total_out": currency.round(total_out),
            "closing": currency.round(closing),
            "ledger_closing": currency.round(ledger_closing),
            "reconciliation": self._reconciliation(closing_split),
        }

    # -- POS sales split like the Z report ------------------------------
    def _pos_sale_lines(self, doc, session_id, order_ids, session_pickings, labels):
        """The exit of a session, split so its first line is the Z report.

        The goods leave the shelf at their shelf price, and that is what 371
        loses. What the till took -- the sales figure of the X and Z reports
        -- is less by the promotions, the discounts given by hand and the
        goods unloaded in a combo below their shelf price, and more by the
        services, which have no shelf. Each comes on a line of its own; the
        combo line takes whatever is left, so the lines still add up to the
        shelf value and the closing balance does not move.
        """
        if "pos.session" not in self.env:
            return [doc]
        currency = self.company_id.currency_id
        session = self.env["pos.session"].sudo().browse(session_id).exists()
        if not session:
            return [doc]
        Order = self.env["pos.order"].sudo()
        orders = Order.browse(list(order_ids))
        if session_pickings:
            orders |= session.order_ids
        orders = orders.filtered(lambda order: order.amount_total >= 0)
        split = self._pos_sale_split(orders)
        base = {**doc, "document": self._pos_session_document(session), "partner": ""}
        lines = [
            {
                **base,
                "partner": self.env._("Collected at the closing of the till"),
                "amount": currency.round(split["collected"]),
            }
        ]
        for kind in ("pos_services", "pos_promotion", "pos_discount"):
            amount = currency.round(split[kind])
            if not currency.is_zero(amount):
                lines.append(
                    {**base, "kind": kind, "label": labels[kind], "amount": amount}
                )
        rest = currency.round(doc["amount"] - sum(line["amount"] for line in lines))
        if not currency.is_zero(rest):
            lines.append(
                {
                    **base,
                    "kind": "pos_combo",
                    "label": labels["pos_combo"],
                    "amount": rest,
                }
            )
        return lines

    def _pos_session_document(self, session):
        """The session's name, with the number of its Z report where the
        till's fiscal module records it on the session."""
        z_number = (
            session["fiscool_z_report_number"]
            if "fiscool_z_report_number" in session._fields
            else False
        )
        if not z_number:
            return session.name
        return self.env._("%(session)s - Z no. %(z)s", session=session.name, z=z_number)

    @api.model
    def _pos_sale_split(self, orders):
        """What the till took for ``orders``, and why it differs from the shelf.

        ``collected`` is the total of the orders, VAT included -- the sales
        of the Z report. ``pos_services`` takes off what was sold without
        stock, ``pos_promotion`` adds back the reward lines of the loyalty
        programs, ``pos_discount`` the percentage given by hand on a line.
        """
        lines = orders.lines
        split = {
            "collected": sum(orders.mapped("amount_total")),
            "pos_services": 0.0,
            "pos_promotion": 0.0,
            "pos_discount": 0.0,
        }
        rewards = "is_reward_line" in lines._fields
        for line in lines:
            if rewards and line.is_reward_line:
                split["pos_promotion"] -= line.price_subtotal_incl
                continue
            if not line.product_id.is_storable:
                split["pos_services"] -= line.price_subtotal_incl
                continue
            if line.discount and line.discount < 100:
                full = line.price_subtotal_incl / (1 - line.discount / 100)
                split["pos_discount"] += full - line.price_subtotal_incl
        return split

    def _reconciliation(self, shop_split):
        """Ledger against the general ledger for the accounts of the shop.

        An account is often shared by several shops (one 378 for the whole
        company): then the general ledger can only be compared with the
        ledger of every retail location booked on it, which is what the
        ``ledger`` column carries, and the row says so.
        """
        Location = self.env["stock.location"]
        resolvers = {
            "371": "_l10n_ro_get_stock_account",
            "378": "_l10n_ro_get_markup_account",
            "4428": "_l10n_ro_get_deferred_vat_account",
        }
        company = self.company_id
        all_locations = self._retail_locations(company)
        shop_locations = all_locations.filtered(
            lambda loc: loc.warehouse_id == self.warehouse_id
        )
        if not shop_locations:
            return []
        # Ledger split per location and product, up to the end date. The
        # account of a row is resolved for its own product: 371 has no
        # location or company default and comes from the product category
        # (mapped by the shop's fiscal position), so one shop can book
        # goods on 371.x and SGR deposits on 4629 - each row must count
        # only on the account its product actually hits.
        self.env.cr.execute(
            """
            SELECT location_id, product_id, SUM(cost), SUM(markup), SUM(vat)
              FROM l10n_ro_retail_markup_line
             WHERE company_id = %s AND date <= %s
             GROUP BY location_id, product_id
            """,
            (company.id, self.date_to),
        )
        ledger_rows = self.env.cr.fetchall()
        Product = self.env["product.product"]
        locations_by_id = {loc.id: loc.with_company(company) for loc in all_locations}
        shop_ids = set(shop_locations.ids)

        rows = []
        for code, method in resolvers.items():
            ledger_by_account = defaultdict(float)
            shops_by_account = defaultdict(set)
            for loc_id, product_id, cost, markup, vat in ledger_rows:
                loc = locations_by_id.get(loc_id)
                if not loc:
                    continue
                account = getattr(loc, method)(product=Product.browse(product_id))
                # Only the shop's own 371/378/4428 are reconciled. A product
                # whose category books its "stock" elsewhere - a packaging
                # deposit held on a liability account (4629), say - is not
                # retail stock, and its general ledger also carries the
                # deposits collected on sales, so comparing it is noise.
                if not account or not (account.code or "").startswith(code):
                    continue
                if code == "371":
                    amount = (cost or 0.0) + (markup or 0.0) + (vat or 0.0)
                elif code == "378":
                    amount = markup or 0.0
                else:
                    amount = vat or 0.0
                ledger_by_account[account] += amount
                shops_by_account[account].add(loc_id)
            accounts = self.env["account.account"].browse(
                [acc.id for acc, ids in shops_by_account.items() if ids & shop_ids]
            )
            for account in accounts:
                ledger = ledger_by_account[account]
                locations = Location.browse(shops_by_account[account])
                balance = sum(
                    self.env["account.move.line"]
                    .sudo()
                    .search(
                        [
                            ("account_id", "=", account.id),
                            ("company_id", "=", company.id),
                            ("parent_state", "=", "posted"),
                            ("date", "<=", self.date_to),
                        ]
                    )
                    .mapped("balance")
                )
                # 378 and 4428 are credit accounts: the ledger carries them
                # as positive amounts, the general ledger as negative ones.
                if code != "371":
                    balance = -balance
                currency = company.currency_id
                rows.append(
                    {
                        "code": code,
                        "account": account.display_name,
                        "shared": bool(locations - shop_locations),
                        "ledger": currency.round(ledger),
                        "balance": currency.round(balance),
                        "difference": currency.round(balance - ledger),
                    }
                )
        return rows

    # ------------------------------------------------------------------
    # Shops kept at cost
    # ------------------------------------------------------------------
    def _shop_locations(self):
        """The internal locations of the shop: its stock, whatever the shelf."""
        return (
            self.env["stock.location"]
            .sudo()
            .search(
                [
                    ("usage", "=", "internal"),
                    ("warehouse_id", "=", self.warehouse_id.id),
                    ("company_id", "=", self.company_id.id),
                ]
            )
        )

    def _tz(self):
        return self.env.user.tz or self.company_id.partner_id.tz or "UTC"

    def _cost_lines(self):
        """The stock moves that entered or left the shop up to the end date.

        A move between two locations of the shop changes nothing on its
        stock and is left out. Each row carries its value signed the way it
        moves the shop's stock: plus on the way in, minus on the way out.
        """
        locations = self._shop_locations()
        if not locations:
            return []
        self.env["stock.move"].flush_model()
        picking = self.env["stock.picking"]
        pos_session = (
            SQL("sp.pos_session_id")
            if "pos_session_id" in picking._fields
            else SQL("NULL")
        )
        pos_order = (
            SQL("sp.pos_order_id") if "pos_order_id" in picking._fields else SQL("NULL")
        )
        self.env.cr.execute(
            SQL(
                """
            SELECT x.*,
                   CASE WHEN x.incoming THEN x.move_value ELSE -x.move_value END
                       AS retail_value,
                   CASE WHEN x.incoming THEN x.qty ELSE -x.qty END AS quantity
              FROM (
                SELECT (sm.date AT TIME ZONE 'UTC' AT TIME ZONE %s)::date AS date,
                       'move' AS origin_type, sm.reference,
                       COALESCE(sm.value, 0) AS move_value,
                       COALESCE(sm.quantity, 0) AS qty,
                       sm.location_dest_id = ANY(%s) AS incoming,
                       sp.id AS picking_id, sp.name AS picking_name,
                       spt.code AS picking_code, %s AS pos_session_id,
                       %s AS pos_order_id,
                       rp.name AS partner_name, src.usage AS src_usage,
                       dst.usage AS dst_usage
                  FROM stock_move sm
                  LEFT JOIN stock_picking sp ON sp.id = sm.picking_id
                  LEFT JOIN stock_picking_type spt ON spt.id = sp.picking_type_id
                  LEFT JOIN res_partner rp ON rp.id = sp.partner_id
                  JOIN stock_location src ON src.id = sm.location_id
                  JOIN stock_location dst ON dst.id = sm.location_dest_id
                 WHERE sm.state = 'done'
                   AND sm.company_id = %s
                   AND (sm.date AT TIME ZONE 'UTC' AT TIME ZONE %s)::date <= %s
                   AND (sm.location_dest_id = ANY(%s)) != (sm.location_id = ANY(%s))
              ) x
             ORDER BY x.date, x.picking_name, x.reference
                """,
                self._tz(),
                locations.ids,
                pos_session,
                pos_order,
                self.company_id.id,
                self._tz(),
                self.date_to,
                locations.ids,
                locations.ids,
            )
        )
        return self.env.cr.dictfetchall()

    def _pos_sales_value(self, order_ids):
        """What the till took for the orders, VAT included: the figure of the
        Z report the storekeeper compares the exits with."""
        if not order_ids or "pos.order" not in self.env:
            return 0.0
        orders = self.env["pos.order"].sudo().browse(order_ids)
        return sum(orders.mapped("amount_total"))

    def _cost_report_data(self):
        """The paper of a shop kept at cost, from its stock moves."""
        currency = self.company_id.currency_id
        opening = 0.0
        documents = {}
        for row in self._cost_lines():
            if row["date"] < self.date_from:
                opening += row["retail_value"]
                continue
            kind, key, label = self._classify(row)
            doc = documents.setdefault(
                key,
                {
                    "kind": kind,
                    "date": row["date"],
                    "document": label,
                    "partner": row["partner_name"] or "",
                    "amount": 0.0,
                    "pos_orders": set(),
                    "pos_session": row["pos_session_id"],
                },
            )
            doc["date"] = max(doc["date"], row["date"])
            doc["amount"] += row["retail_value"]
            if row["pos_order_id"]:
                doc["pos_orders"].add(row["pos_order_id"])

        labels = self._kind_labels()
        entries, exits = [], []
        for doc in sorted(documents.values(), key=lambda d: (d["date"], d["document"])):
            orders = doc.pop("pos_orders")
            session_id = doc.pop("pos_session")
            if currency.is_zero(doc["amount"]):
                continue
            doc["label"] = labels[doc["kind"]]
            if doc["kind"] == "pos_sale":
                doc["sales"] = currency.round(self._pos_sales_value(list(orders)))
                session = self.env["pos.session"].sudo().browse(session_id)
                doc["document"] = self._pos_session_document(session)
            if doc["kind"] in ENTRY_KINDS:
                entries.append(doc)
            else:
                doc["amount"] = -doc["amount"]
                exits.append(doc)
        total_in = sum(d["amount"] for d in entries)
        total_out = sum(d["amount"] for d in exits)
        closing = opening + total_in - total_out
        return {
            "opening": currency.round(opening),
            "entries": entries,
            "exits": exits,
            "total_in": currency.round(total_in),
            "total_out": currency.round(total_out),
            "closing": currency.round(closing),
            "ledger_closing": currency.round(closing),
            "reconciliation": self._cost_reconciliation(),
        }

    def _cost_reconciliation(self):
        """The shop's stock accounts against the general ledger.

        Each move is booked on the valuation account the localization wrote
        on it: the account of the destination on the way in, of the source on
        the way out. The stock of every internal location is summed per
        account, so an account shared with other shops is compared for all
        of them, and the row says so.
        """
        company = self.company_id
        shop = self._shop_locations()
        if not shop:
            return []
        self.env.cr.execute(
            SQL(
                """
            SELECT account_id, SUM(amount) AS ledger, SUM(shop_amount) AS shop,
                   BOOL_OR(NOT in_shop AND amount != 0) AS shared
              FROM (
                SELECT COALESCE(sm.l10n_ro_transfer_account_id,
                                sm.l10n_ro_account_id) AS account_id,
                       sm.value AS amount,
                       CASE WHEN sm.location_dest_id = ANY(%s)
                            THEN sm.value ELSE 0 END AS shop_amount,
                       sm.location_dest_id = ANY(%s) AS in_shop
                  FROM stock_move sm
                  JOIN stock_location dst ON dst.id = sm.location_dest_id
                 WHERE sm.state = 'done' AND sm.company_id = %s
                   AND dst.usage = 'internal'
                   AND (sm.date AT TIME ZONE 'UTC' AT TIME ZONE %s)::date <= %s
                UNION ALL
                SELECT sm.l10n_ro_account_id, -sm.value,
                       CASE WHEN sm.location_id = ANY(%s)
                            THEN -sm.value ELSE 0 END,
                       sm.location_id = ANY(%s)
                  FROM stock_move sm
                  JOIN stock_location src ON src.id = sm.location_id
                 WHERE sm.state = 'done' AND sm.company_id = %s
                   AND src.usage = 'internal'
                   AND (sm.date AT TIME ZONE 'UTC' AT TIME ZONE %s)::date <= %s
              ) x
             WHERE account_id IS NOT NULL
             GROUP BY account_id
                """,
                shop.ids,
                shop.ids,
                company.id,
                self._tz(),
                self.date_to,
                shop.ids,
                shop.ids,
                company.id,
                self._tz(),
                self.date_to,
            )
        )
        currency = company.currency_id
        rows = []
        for row in self.env.cr.dictfetchall():
            account = self.env["account.account"].sudo().browse(row["account_id"])
            # an account the shop never touched is not the shop's
            self.env.cr.execute(
                SQL(
                    """
                SELECT 1 FROM stock_move
                 WHERE state = 'done' AND company_id = %s
                   AND ((location_dest_id = ANY(%s)
                         AND COALESCE(l10n_ro_transfer_account_id,
                                      l10n_ro_account_id) = %s)
                        OR (location_id = ANY(%s) AND l10n_ro_account_id = %s))
                 LIMIT 1
                    """,
                    company.id,
                    shop.ids,
                    account.id,
                    shop.ids,
                    account.id,
                )
            )
            if not self.env.cr.fetchone():
                continue
            balance = sum(
                self.env["account.move.line"]
                .sudo()
                .search(
                    [
                        ("account_id", "=", account.id),
                        ("company_id", "=", company.id),
                        ("parent_state", "=", "posted"),
                        ("date", "<=", self.date_to),
                    ]
                )
                .mapped("balance")
            )
            ledger = row["ledger"] if row["shared"] else row["shop"]
            rows.append(
                {
                    "code": account.code,
                    "account": account.display_name,
                    "shared": bool(row["shared"]),
                    "ledger": currency.round(ledger or 0.0),
                    "balance": currency.round(balance),
                    "difference": currency.round(balance - (ledger or 0.0)),
                }
            )
        return rows
