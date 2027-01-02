## 19.0.1.4.0 (2027-01-02)

- POS sales are one line per session, as one Z report closes it, named
  after the session and its Z number when the till records it.
- In a shop kept at shelf price, the exit of a session is split: what the
  till took (the sales of the X and Z report), the services sold without
  stock, the promotions, the discounts given by hand, and the combo
  products unloaded below their shelf price. The
  lines add up to the shelf value, so the closing balance does not change.
