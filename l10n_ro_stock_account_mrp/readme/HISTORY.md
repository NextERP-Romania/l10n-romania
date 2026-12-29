## 19.0.1.4.0

- Production overhead as a percentage on the product category: added to the
  cost of the finished product on the manufacturing order (components plus
  work center cost) and by "Compute Price from BoM".

## 19.0.1.3.0

- The hourly cost of a work center is the sum of an operating cost and an
  overhead cost per hour. On install the existing hourly cost becomes the
  operating cost. Finished work orders keep the overhead rate and show the
  absorbed overhead.
- Price differences of the finished products at standard price on 348, per
  warehouse: posted when a manufacturing order is done and when the
  standard price changes, allocated monthly with a coefficient per category
  and warehouse.
- Work in progress 331 = 711 at month end, on every consumption and time,
  or only for the orders over several months; reversed when the finished
  product is received.

## 19.0.1.2.0

- The overrides of `_get_last_in` and `_get_kit_value_per_unit` are removed:
  Odoo (sale_mrp, "compute the cost of kits per component") no longer returns
  the price of a kit as the unit price of its component moves. The test of
  the component cost after a kit return is kept.
