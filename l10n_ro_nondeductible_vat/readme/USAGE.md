On a vendor bill line, the situation comes from the product or is chosen
in the *Non Deductible* column. The tax and the deductibility of the line
follow it; clearing the situation brings the regular tax back.

On a consumption, the situation comes from the operation type or is
chosen on the move. On an inventory, choose it on the line with the
missing quantity. The VAT deducted on reception is adjusted (credit 4426,
debit the non-deductible VAT expense) and the expense moves to the
non-deductible account. The non-deductible base and VAT move from the
deductible grids to their non-deductible counterpart (24 to 24_2).

Goods given away free of charge above the legal threshold are delivered
from a sale order at price 0, with the situation *Goods given free of
charge above the threshold* on the line (or on the product). Validating
the delivery note creates a draft self-invoice in the name of the
company, at the cost of the goods, with the collected VAT. Posting it
closes its receivable against the non-deductible VAT expense, so the net
entry is 635 = 4427. A return of the delivery creates a self credit note.
The sale order is invoiced at 0.
