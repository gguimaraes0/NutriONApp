import unittest

from antropo.calc import consolidate, consolidate_all


class MeasuresTest(unittest.TestCase):
    def test_average_when_two_close_measures(self):
        c = consolidate(87.1, 87.1, None, 1)
        self.assertEqual(c.final, 87.1)
        self.assertFalse(c.needs_third)
        self.assertEqual(c.error_pct, 0)

    def test_error_is_signed_and_relative_to_mean(self):
        c = consolidate(10, 12, None, 5)
        self.assertAlmostEqual(c.error_pct, 2 / 11)
        self.assertTrue(c.needs_third)

    def test_threshold_is_inclusive(self):  # |erro| >= limite pede 3ª medida, como a planilha
        self.assertTrue(consolidate(99.5, 100.5, None, 1).needs_third)
        self.assertFalse(consolidate(99.6, 100.4, None, 1).needs_third)

    def test_third_measure_uses_median(self):
        self.assertEqual(consolidate(10, 12, 11, 5).final, 11)
        self.assertEqual(consolidate(36, 41, 38, 5).final, 38)
        self.assertEqual(consolidate(10, 12, 20, 5).final, 12)

    def test_third_measure_zero_is_ignored(self):
        self.assertEqual(consolidate(10, 12, 0, 5).final, 11)

    def test_missing_measure_gives_no_final(self):
        for args in [(None, 10), (10, None), (0, 10), (None, None)]:
            c = consolidate(*args, None, 1)
            self.assertIsNone(c.final)
            self.assertIsNone(c.error_pct)
            self.assertFalse(c.needs_third)

    def test_limits_by_group(self):
        res = consolidate_all({"mass": (80, 80.9), "sf_triceps": (10, 10.4)})
        self.assertTrue(res["mass"].needs_third)         # 1,12% >= 1%
        self.assertFalse(res["sf_triceps"].needs_third)  # 3,9% < 5%


if __name__ == "__main__":
    unittest.main()
