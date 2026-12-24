import unittest

from paths import normalize


class PathTests(unittest.TestCase):
    def test_parent_components(self):
        self.assertEqual(normalize("/a/b/../c"), "/a/c")

    def test_cannot_go_above_root(self):
        self.assertEqual(normalize("/../../a"), "/a")

    def test_root_and_separators(self):
        self.assertEqual(normalize("/"), "/")
        self.assertEqual(normalize("//a/./b//"), "/a/b")
