## Registering a payment

Post a payment in a cash journal which keeps a register, from the payment
itself or from the *Register Payment* button of an invoice. The payment
takes its number from the sequence of its kind, and the register of the day
gets a line for it, reconciled with the payment.

The line is already reconciled, so it does not show up in the bank
reconciliation screen, and the balance of the register follows the payments
of the day.

Cancelling a payment, or setting it back to draft, takes its register line
away with it; posting it again makes a new one. A payment posted again with
the same amount on another day moves to the register of that day, unless it
is alone in its own register, which then simply follows it.

## Cash in and cash out slips

A line made straight in the register, without a payment behind it, joins
the register of its day too.

## The balance of the register

Each register starts from the ending balance of the register before it, and
ends with that opening balance plus the lines of the day. A payment posted,
cancelled or moved to another day reaches the registers of the days after
it too.

The *Ending Balance* follows the lines as long as nobody declares another
one. Once it is changed by hand, to the money counted, it is kept, and the
register of the next day starts from it.
