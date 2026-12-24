import unittest

from chunks import chunk


class ChunkTests(unittest.TestCase):
    def test_keep_remainder(self):
        self.assertEqual(chunk([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]])
        self.assertEqual(chunk([1], 3), [[1]])

    def test_empty_and_exact(self):
        self.assertEqual(chunk([], 2), [])
        self.assertEqual(chunk([1, 2, 3, 4], 2), [[1, 2], [3, 4]])

    def test_nonpositive_size(self):
        for size in (0, -1):
            with self.assertRaises(ValueError):
                chunk([1, 2], size)
