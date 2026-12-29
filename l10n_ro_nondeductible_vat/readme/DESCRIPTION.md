Romanian layer of the non deductible situations of the
`account_nondeductible_*` modules (bills, stock):

- the standard Romanian situations: car with mixed use (50% of the VAT and
  of the expense, monthly cap 1,500), car used only for the business,
  personal use, consumption for non deductible purposes, inventory loss not
  attributable, protocol expenses above the threshold, perishables above the
  legal norms, purchases without a compliant supporting document (100% of the
  VAT), goods given free of charge above the threshold (self-invoice);
- the adjustment journal (NDED) and the self-invoice journal (AUTOF), the
  self-invoice taxes and their fiscal position;
- the Romanian stock accounting: the non deductible part of the consumption,
  inventory loss and usage giving moves, and of their returns;
- the VAT collected by a self-invoice booked on 6352.

The bill keeps the regular tax (21%, 11%...). The situation gives the non
deductible share of its VAT (*Non Deductible VAT (%)*); the adjustment entry
books that share of the base back with the regular tax and again with the
same tax marked non deductible. The marked base and its VAT go from row 24
of the D300 to row 24.2 (the non deductible grids set on the deductible
grids of the tax report), the VAT out of 4426 onto:

1. the account of the situation, if set (e.g. 635);
2. else the non deductible VAT account of the company (Accounting settings,
   635 by default);
3. or, when the situation splits it (*Expense And Non Deductible VAT
   Account*), the non deductible share of the expense of that VAT on the
   non deductible account of the account of the line (e.g. 602 to 602202)
   and the rest on the account above.

For the purchase of a fixed asset, the non deductible VAT can be added to
the value of the asset instead (option on the bill line), e.g. half of the
VAT of a car with mixed use.

The SAF-T file (D406) reports the marked line with the non deductible code
of the regular tax (e.g. 391104 for 21% with 50% deductible, 351104 when
nothing is deductible). No non deductible taxes are needed; a situation
without a VAT percent still uses the non deductible taxes of the tax mapping
of its fiscal position (former setup).

The setup runs on install, with the Romanian chart of accounts and on
upgrade; it is idempotent: it adds the missing situations. Posted entries
are not changed.
