## 19.0.0.12.3 (2026-12-10)

- A DVI can no longer be posted before the reception of its goods. Its landed
  cost would stay in draft with no transfer and never reach the reception;
  posting now stops with a message to validate the reception first.
- The DVI has its own receptions, proposed from the purchase orders of its
  invoices and editable: the goods declared in customs can be booked on a
  reception other than the one of the invoice.

## 19.0.0.10.0 (2026-11-23)

- The DVI carries its own accounts for the customs duty, the customs
  commission and the VAT paid at customs. They start from the customs duty
  and commission products and can be changed on each DVI.
- The customs duty and commission products are created with the first 446x
  and 447x account: the search for them never matched before, so the duty
  and the VAT paid at customs landed on the expense account of the product
  category (607).
- A DVI can be created in code or by import: the defaults are ids, not
  records.
