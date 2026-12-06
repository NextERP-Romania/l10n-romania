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
takes that share out of the deductible VAT (4426, row 24 of the D300) and
books it, with the non deductible grid (`24_2 - VAT`, row 24.2), on:

1. the account of the situation, if set (e.g. 635);
2. else the non deductible account of the account of the line (e.g. 602 to
   602202);
3. else the non deductible VAT account of the company (Accounting settings,
   635 by default).

The base stays on row 24: only the non deductible VAT is reported on row
24.2. The non deductible grids come with the tax report of the Romanian
enterprise localization; without it the lines have no grid.

The non deductible taxes of the chart (`tva_ned_*`) are neither used nor
changed; a situation without a VAT percent still uses the non deductible
taxes of the tax mapping of its fiscal position (former setup).

The setup runs on install, with the Romanian chart of accounts and on
upgrade; it is idempotent: it adds the missing situations. Posted entries
are not changed.
