Romanian layer of the non deductible situations of the
`account_nondeductible_*` modules (bills, stock):

- the standard Romanian situations: car with mixed use (50%, monthly cap
  1,500), car used only for the business, personal use, consumption for non
  deductible purposes, inventory loss not attributable, protocol expenses
  above the threshold, perishables above the legal norms, purchases without a
  compliant supporting document (100%), goods given free of charge above the
  threshold (self-invoice);
- their fiscal positions with the non deductible taxes: the 50% non
  deductible taxes of the chart, the 100% non deductible taxes and the
  collected VAT of the self-invoices;
- the adjustment journal (NDED) and the self-invoice journal (AUTOF);
- the Romanian stock accounting: the non deductible part of the consumption,
  inventory loss and usage giving moves, and of their returns;
- the VAT collected by a self-invoice booked on 6352.

This module is the single source of truth of the Romanian non deductible
taxes (`tva_ned_<rate>_50`, `tva_ned_<rate>_100`), whatever created them:

- 50%: half of the VAT on 4426 with the deductible grid (row 24), in the tax
  closing; half on 6352 with the non deductible grid (row 24.2), out of it;
- 100%: the whole VAT on 6352 with the non deductible grid, out of the tax
  closing;
- the base stays on the deductible base grid (row 24): a base line cannot be
  split between two grids, only the non deductible VAT is on row 24.2.

The non deductible grids (`24_2 - VAT`, `25_2 - VAT`...) are used when the tax
report has them (Romanian enterprise localization). An existing 100% tax of
the chart is reused, never duplicated.

The 50% non deductible taxes of the chart are moved from the regimes of the
bills (national, intra-community) to the fiscal position of the situations:
they are used only in the adjustment entries, never on the bills.

The setup runs on install, with the Romanian chart of accounts and on
upgrade; it is idempotent: it adds the missing situations and brings the
repartition of the non deductible taxes in line. Posted entries keep their
accounts and grids.
