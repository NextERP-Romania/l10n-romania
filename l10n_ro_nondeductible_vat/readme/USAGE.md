The situations are created with the Romanian chart of accounts, when the
module is installed or upgraded.

1. Create the vendor bill with the regular deductible tax (e.g. 21%).
2. Choose the non deductible situation on the line (e.g. car with mixed use).
3. Confirm the bill: the adjustment entry is booked in the NDED journal; it
   books the non deductible VAT from 4426 to 6352 (row 24.2 of the D300).
4. Reset to draft or cancel the bill: the adjustment entry is cancelled (or
   reversed when its period is locked); confirming the bill again books a new
   one.

The same situations are chosen on the transfers or the counted quantities; see
the usage of `account_nondeductible_base` for the entries booked.
