import unittest

from dedupe import unique


class UniqueTests(unittest.TestCase):
    def test_first_occurrence_order(self):
        self.assertEqual(unique(["a", "b", "a", "c", "b"]), ["a", "b", "c"])

    def test_unhashable_items(self):
        self.assertEqual(unique([[1], [2], [1]]), [[1], [2]])

    def test_empty_and_adjacent(self):
        self.assertEqual(unique([]), [])
        self.assertEqual(unique([1, 1, 2, 2]), [1, 2])
