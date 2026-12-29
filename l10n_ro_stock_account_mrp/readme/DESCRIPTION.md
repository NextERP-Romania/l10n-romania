Glue module between `l10n_ro_stock_account` and `sale_mrp` / `mrp_account`.

It checks that the cost of a kit component stays its own unit value when a
customer return of a kit is the last incoming move and the FIFO stock gets
empty (e.g. a pack of 12 must not set the component cost to 12 x its price).
Odoo now prices the component moves of a kit per component, so the module
no longer overrides anything.

The hourly cost of a work center is split in two parts: the operating cost
(energy, maintenance, depreciation of the machine) and the overhead absorbed
per hour (indirect production costs). The hourly cost used by Odoo is their
sum. Labour stays on the employees.

The overhead rate is set from the budgeted overhead divided by the normal
working hours and is reviewed every 3 or 6 months. A new rate applies to the
work orders finished after the change; finished work orders keep the rate
they were valued at. Each finished work order shows the overhead it absorbed,
to compare with the actual overhead at month end.

Instead of an hourly rate, the overhead can be a percentage set on the
product category (*Production Overhead (%)*, for example on the finished
products). When a manufacturing order is done, that percentage of the
components consumed plus the work center cost is added to the cost of the
finished product, and the order shows the overhead it added. "Compute Price
from BoM" adds it too, so a standard price includes the same overhead; a
semi-finished product brings the percentage of its own category. Use either
the percentage or the overhead rate of the work centers, not both.

For finished products valued at standard price (Romanian companies):

- When a manufacturing order is done, the difference between its actual cost
  (components, also those taken out before the close, work centers, extra
  cost) and the standard value is booked 348 = 711, in red when the actual
  cost is lower.
- When the standard price changes, for example after "Compute Price from
  BoM" with the new overhead rates, the stock on hand is revalued 345 = 348
  for the quantity of each warehouse: the stock account follows the
  standard price and the actual cost of the stock stays the same.
- The standard price is one per company, but the differences are kept per
  warehouse: a warehouse with a higher overhead keeps its own differences.
  Every 348 line carries its warehouse; the warehouse can also have its own
  348 account (else the price difference account of the category, then
  3482).
- At month end, *Accounting > Accounting > Closing > Product Price
  Differences (348)* computes per category and warehouse the coefficient
  K = 348 up to the end of the month / (closing stock + outflows of the
  month, both at standard price) - the same as (opening 345 + 345 entered)
  when each warehouse has its own stock account - and moves K x the
  outflows from 348 to the account of each outflow: 711 for sales, the
  consumption account for internal use, the 348 of the receiving warehouse
  for a transfer.

The work in progress (331 = 711) is booked as the company chooses
(*Settings > Manufacturing > Work in Progress*):

- **At month end** - the *Manufacturing WIP* entry of Odoo, with the
  Romanian accounts (601 = 301 for the components handed to production,
  331 = 711 for components and times), reversed the next day.
- **On every consumption and time** - each component taken out before the
  close (with a module that consumes early) and each time recorded on an
  open order is booked 331 = 711 at its own date, one entry per day.
- **Only for the orders running over several months** - as soon as an order
  has consumptions or times in two months, what was recorded so far is
  booked at its own dates and the order is marked; from then on every
  consumption and time of the order is booked. A daily job marks the orders
  of the past months that have no activity in the current month.

Without a module that takes the components out before the close (such as
`mrp_consumption_time`), the components leave the stock only when the order
is closed: the last two modes then book the recorded time only, and the
settings show a warning. The month end wizard takes the declared
components as well.

The time is valued at the work center cost, plus the employee cost when the
time carries one. When the finished or semi-finished product is received,
the work in progress of the order is reversed 711 = 331. A date in a locked
period moves to the first open day. The accounts are the production WIP
accounts of the company, 331 and 711 when they are not set.
