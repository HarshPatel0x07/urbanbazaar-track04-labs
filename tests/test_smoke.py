import unittest


class SmokeTest(unittest.TestCase):
    def test_synthetic_order_total(self):
        lines = [8800, 13100, 107040]
        self.assertEqual(sum(lines), 128940)


if __name__ == "__main__":
    unittest.main()