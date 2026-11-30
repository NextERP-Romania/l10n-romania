Romanian rules on the OCA asset management:

- the depreciation starts the month after the asset is put in use;
- a depreciation journal and the standard asset profiles (constructions,
  technical installations, measuring devices, means of transport,
  furniture, software) are created for the Romanian companies, with their
  class of the catalogue of fixed assets;
- the catalogue of fixed assets (HG 2139/2004, with its classes, useful
  lives and the a) / b) variants) is loaded; the class of the profile and of
  the asset is reported in the SAF-T (D406) assets file;
- the disposal is booked on the residual value: 281x = 21x for the
  depreciation and 6583 = 21x for the value not depreciated;
- a fixed assets statement for a period: gross value and depreciation at
  the start, movements and at the end, and the non-deductible depreciation
  when `account_nondeductible_asset` is installed.

The deductible cap and the non-deductible share of the depreciation (e.g.
1,500 lei a month and 50% for a car with mixed use) come with
`account_nondeductible_asset`.
