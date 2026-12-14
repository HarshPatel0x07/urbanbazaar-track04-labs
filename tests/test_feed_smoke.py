import unittest
from src.check_feed import sum_paise


class FeedTest(unittest.TestCase):
    def test_sum(self):
        self.assertEqual(sum_paise([8800, 13100]), 21900)


if __name__ == "__main__":
    unittest.main()