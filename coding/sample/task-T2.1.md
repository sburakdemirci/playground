---
id: T2.1
exec: standard
test: light-check
---

## Goal
The cart reports the discount amount, for the receipt.

## Cited IDs
- edd-01.2: total is subtotal minus discount

## Files in scope
- shop/cart.py

## Interfaces and signatures
- `Cart.discount_cents() -> int`

## Behaviours and edge cases to test
- existing tests stay green

## Verification commands
- python3 kb-tools/run_tests.py

## Gates
- none

## Done when
- [ ] all tests green
