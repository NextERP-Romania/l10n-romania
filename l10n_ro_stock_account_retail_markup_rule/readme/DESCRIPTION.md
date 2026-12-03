Minimum markup rules for Romanian retail shops whose stock is kept at the
shelf price (VAT included).

Shops are grouped in zones. Each zone has a manager, the counties it
covers and its own shelf pricelist, placed between the national shelf
pricelist and the pricelists of the shops.

A minimum markup percent can be set on a product, a product category, a
supplier or a zone. The most specific one applies: product, then category
(the closest parent category first), then supplier, then zone.

When goods are received from a supplier into a shop of a zone, the module
computes the lowest shelf price that keeps the minimum markup over the
highest unit cost among the goods received and the goods still in stock in
the shops of the zone, VAT included. When that price is above the current
shelf price of the zone, a shelf price proposal is opened for the zone
manager.
