"""A shopping cart. Money is always integer cents."""


class Cart:
    def __init__(self):
        self._lines = []

    def add(self, name, price_cents, qty=1):
        if price_cents < 0 or qty < 1:
            raise ValueError("price must be >= 0 and qty >= 1")
        self._lines.append((name, price_cents, qty))

    def subtotal_cents(self):
        return sum(price * qty for _, price, qty in self._lines)

    def total_cents(self):
        return self.subtotal_cents()
