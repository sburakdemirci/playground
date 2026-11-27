# Shop notes

tiny-shop is a small web shop that sells stationery. One Python package, no database yet.
Goals: correct money handling, simple checkout.

## Cart rules

All prices are integer cents. The cart total is the sum of price times quantity.
A line with quantity below 1 is rejected.

## How to run the tests

Run `python3 -m unittest discover -s tests -t . -q` from the repository root.
See also [[glossary]] and [[Checkout flow]].

## Rounding

Discounts are rounded down to a whole cent.
