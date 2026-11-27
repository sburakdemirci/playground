# Plan: tiny-shop

Status: DRAFT

This file stands in for the breakdown planner's output in the kit's own test (tests/run_demo.py).

## T1 Discount codes and shipping

### T1.1 Percent discount code on the cart
- risk: no
- depends: -
- cites: edd-01.1, edd-01.2, feat-cart
- accept:
  - a 10 percent code on a 1700 cent cart gives a total of 1530
  - the discount is rounded down to a whole cent
  - a second code replaces the first
  - a percent outside 1 to 90 raises ValueError
  - a cart with no code behaves as today

### T1.2 Free shipping threshold
- risk: yes
- depends: T1.1
- cites: edd-02, edd-02.1
- accept:
  - shipping is 0 for an empty cart
  - shipping is 500 below 5000 cents after discount, 0 at or above

## T2 Receipt

### T2.1 Discount amount on the cart
- risk: no
- depends: T1.1
- cites: edd-01.2
- accept:
  - the cart reports the discount amount in cents
