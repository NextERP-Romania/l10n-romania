## 20.0.1.1.0

- **The cash handed back on a refund is flagged as a payment disposal.** The
  statement line that pays the credit note out of the till now carries
  *Payment Disposal*, so it is numbered from the cash journal's cash-out
  sequence and listed with the other disposals, like one made by hand in the
  cash register. A cash in / cash out of a Romanian till is flagged the same
  way.
- **The payment disposal names the cashier.** Where the till logs in with
  badges, the cash line of a refund carries the employee who handed the money
  back.
- **A return takes back the lots of the receipt.** The lots that were really
  delivered for the refunded line win, the lots typed on the receipt are the
  fallback.
- **The return reception is printed at the till**, right after the payment
  disposal.
