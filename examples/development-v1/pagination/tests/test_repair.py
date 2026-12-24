import unittest

from pagination import paginate


class PaginationTests(unittest.TestCase):
    def test_full_page(self):
        self.assertEqual(paginate(list(range(10)), 1, 3), [0, 1, 2])

    def test_last_page(self):
        self.assertEqual(paginate(list(range(10)), 4, 3), [9])

    def test_empty_page(self):
        self.assertEqual(paginate([], 1, 3), [])

    def test_invalid_arguments(self):
        for page, size in [(0, 3), (-1, 3), (1, 0), (1, -2)]:
            with self.subTest(page=page, size=size):
                with self.assertRaises(ValueError):
                    paginate([1, 2, 3], page, size)
