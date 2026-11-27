---
id: T1.1
exec: standard
test: tdd
---

## Goal
The cart accepts one percent discount code, and `total_cents` subtracts the discount.

## Cited IDs
- edd-01.1: how a code is applied
- edd-01.2: what the total returns
- feat-cart: money is integer cents

## Files in scope
- shop/cart.py
- tests/test_cart.py

## Interfaces and signatures
- `Cart.apply_code(code: str, percent: int) -> None`, raises `ValueError` when percent is outside 1 to 90
- `Cart.total_cents() -> int`, subtotal minus the discount, rounded down

## Behaviours and edge cases to test
- 10 percent on 1700 gives 1530
- 15 percent on 333 gives 284 (49.95 rounds down to 49)
- a second code replaces the first
- percent 0 and percent 91 raise ValueError
- no code: total equals subtotal

## Verification commands
- python3 kb-tools/run_tests.py

## Gates
- any change to `add` or to what subtotal means

## Done when
- [ ] all tests green
- [ ] no float in the cart code
