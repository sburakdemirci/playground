# EDD: Discount codes for tiny-shop

Customers can type a discount code at checkout. This document covers the first version.
Out of scope: stacking several codes, codes per customer.

## 1. Percent discount codes

A discount code has a name and a whole percent between 1 and 90.

### 1.1 Applying a code

- `Cart.apply_code(code, percent)` stores one code. A second call replaces the first.
- The discount is taken from the subtotal. It is rounded down to a whole cent.
- A percent outside 1 to 90 raises `ValueError`.

### 1.2 Total

- `Cart.total_cents()` returns the subtotal minus the discount.
- A cart with no code behaves exactly as today.

## 2. Free shipping threshold

Shipping costs 500 cents. It is free when the subtotal after the discount is 5000 cents or more.

### 2.1 Shipping amount

- `Cart.shipping_cents()` returns 0 for an empty cart.
- It returns 0 at or above the threshold, otherwise 500.
