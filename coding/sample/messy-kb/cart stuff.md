## Cart rules

All prices are integer cents. The cart total is the sum of price times quantity.
A line with quantity below 1 is rejected.

## Rounding

Discounts are rounded to the nearest cent, half up.

## Cart component

`shop/cart.py` holds the `Cart` class. It keeps lines in memory as (name, price_cents, qty).
Public methods: `add`, `subtotal_cents`, `total_cents`.
