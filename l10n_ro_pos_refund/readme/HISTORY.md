## 19.0.1.4.3

- Test: a Point of Sale / User with no accounting rights closes his session,
  prints the daily sale report and the payment disposal of a cash move.

## 19.0.1.4.2

- **The payment disposal names the cashier.** Where the till logs in with
  badges, the cash line of a refund now carries the employee who handed the
  money back, so the closing lists it under that person instead of under no
  one.

## 19.0.1.4.1

- **The cash handed back on a refund is flagged as a payment disposal.** The
  statement line that pays the credit note out of the till now carries
  *Payment Disposal*, so it is numbered from the cash journal's cash-out
  sequence and listed with the other disposals, like one made by hand in the
  cash register.
