import unittest

from intervals import overlaps


class OverlapTests(unittest.TestCase):
    def test_touching_is_not_overlap(self):
        self.assertFalse(overlaps((0, 2), (2, 4)))

    def test_empty_or_reversed(self):
        self.assertFalse(overlaps((2, 2), (0, 3)))
        self.assertFalse(overlaps((3, 1), (0, 4)))

    def test_overlap_and_disjoint(self):
        self.assertTrue(overlaps((-2, 2), (0, 3)))
        self.assertFalse(overlaps((0, 1), (2, 3)))
