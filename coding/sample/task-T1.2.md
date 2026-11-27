---
id: T1.2
exec: standard
test: tdd
---

## Goal
The cart reports the shipping amount, free from the threshold.

## Cited IDs
- edd-02: the threshold rule
- edd-02.1: the shipping amount

## Files in scope
- shop/cart.py
- tests/test_cart.py

## Interfaces and signatures
- `Cart.shipping_cents() -> int`

## Behaviours and edge cases to test
- empty cart: 0
- 4999 after discount: 500
- 5000 after discount: 0

## Verification commands
- python3 kb-tools/run_tests.py

## Gates
- the threshold applies after the discount: a different reading is a question for Burak

## Done when
- [ ] all tests green
