## 19.0.1.16.0

- **A POS user can print the daily sale report of his session.** The core
  report counts the session's payments (`account.payment`), which a Point of
  Sale / User may not read. For sessions the user may read, the report data is
  gathered in sudo; no access right is added.
