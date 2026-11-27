import unittest

from shop.cart import Cart


class CartTest(unittest.TestCase):
    def test_empty_cart_is_zero(self):
        self.assertEqual(Cart().total_cents(), 0)

    def test_total_sums_lines(self):
        cart = Cart()
        cart.add("pen", 250, qty=2)
        cart.add("book", 1200)
        self.assertEqual(cart.total_cents(), 1700)

    def test_rejects_negative_price(self):
        with self.assertRaises(ValueError):
            Cart().add("pen", -1)


if __name__ == "__main__":
    unittest.main()
