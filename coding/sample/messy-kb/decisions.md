---
tags: [decisions]
---
# Decisions

## Money is integer cents

Context: floating point prices gave wrong totals in a prototype.
Decision: every amount is an integer number of cents.
Consequence: no float appears in the cart code.
Date: 2026-02-10. Status: decided.

## One discount code per cart

Context: stacking codes makes the total hard to explain.
Decision: a cart holds at most one code. A new code replaces the old one.
Date: 2026-03-05. Status: decided.
