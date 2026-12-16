## 20.0.1.2.0

- A new shelf price reaches the till when the Proces Verbal is posted, not
  when the price is changed. The automatic draft pins the old price on the
  shop's own retail pricelist, one fixed rule per product, and posting removes
  it. Every shop keeps its own pins, so one shop posting does not move the
  price in another. A cancelled draft leaves the old price pinned as an
  ordinary rule, because the stock is still valued at it. Shops without stock
  get no document and no pin, and take the new price at once.
- A reception into a shop whose shelf price is below cost drafts a price
  change with the minimum shelf price as the proposed price, then refuses the
  reception as before; once the document is posted the reception goes
  through.
- The journal of a draft price change is required.
