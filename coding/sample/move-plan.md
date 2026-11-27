# KB move plan

Status: DRAFT

This file stands in for the librarian's proposal in the kit's own test (tests/run_demo.py).
In real use the librarian subagent writes these rows from the inventory.

| ref | action | dest | status | note |
|---|---|---|---|---|
| S1.1 | move | projects/tiny-shop/overview.md | stated | |
| S1.2 | move | projects/tiny-shop/features/cart.md | stated | |
| S1.3 | move | projects/tiny-shop/howto/run-tests.md | stated | dangling link [[Checkout flow]] |
| S1.4 | move | projects/tiny-shop/features/discount-codes.md | stated | |
| S2 | move | projects/tiny-shop/architecture/error-codes.md | stated | S2.2 is oversized (97 lines), not split |
| S3.1 | dup | S1.2 | | same text as S1.2 |
| S3.2 | conflict | projects/tiny-shop/features/discount-codes.md | draft | disagrees with S1.4: round down, or to the nearest cent half up? |
| S3.3 | move | projects/tiny-shop/architecture/cart.md | stated | |
| S4 | move | shared/conventions.md | stated | holds for every project |
| S5.1 | skip | | | empty container heading, each decision gets its own file |
| S5.2 | move | projects/tiny-shop/decisions/money-is-integer-cents.md | decided | |
| S5.3 | move | projects/tiny-shop/decisions/one-discount-code-per-cart.md | decided | |
| S6 | move | projects/tiny-shop/glossary.md | stated | dangling link [[Missing Page]] |
| S7* | move | projects/tiny-shop/log/2026-03-02-meeting.md | draft | holds a real fact (shipping 500, free from 5000), see kb-proposals |
