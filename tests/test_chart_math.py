import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ui.chart_math import flow_rows, fmt_bar, fmt_compact, fmt_tick, label_step, nice_scale, percentages  # noqa: E402


class ChartMath(unittest.TestCase):
    def test_scale_covers_data_with_round_ticks(self):
        for lo, hi in ((0, 873), (-420, 1300), (0, 0), (5, 5), (0.2, 0.9)):
            a, b, ticks = nice_scale(lo, hi, 5)
            self.assertLessEqual(a, min(lo, 0)); self.assertGreaterEqual(b, max(hi, 0))
            self.assertGreaterEqual(len(ticks), 2)
        self.assertEqual(nice_scale(0, 873, 5)[2], [0, 250, 500, 750, 1000])

    def test_no_zero_scale_for_temperatures(self):
        a, b, _ = nice_scale(18.2, 27.9, 5, include_zero=False)
        self.assertTrue(a > 0 and a <= 18.2 and b >= 27.9)

    def test_percentages_sum_to_100(self):
        for vals in ([1, 1, 1], [3] * 6 + [7], [50, 30, 20], [1, 1000]):
            self.assertEqual(sum(percentages(vals)), 100)

    def test_formats(self):
        self.assertEqual(fmt_tick(1500, 500), "1.5k"); self.assertEqual(fmt_tick(22.5, 2.5), "22.5")
        self.assertEqual(fmt_tick(-500, 500), "-500"); self.assertEqual(fmt_bar(12345), "12.3k")

    def test_label_thinning(self):
        self.assertEqual(label_step(6, 80, 30), 1); self.assertEqual(label_step(30, 20, 40), 3)


class ChartFitHelpers(unittest.TestCase):
    def test_compact_figures_are_short(self):
        self.assertEqual(fmt_compact(12345), "12.3k"); self.assertEqual(fmt_compact(2_000_000), "2M")
        self.assertEqual(fmt_compact(480), "480"); self.assertEqual(fmt_compact(-4200), "-4.2k")
        for v in (1, 99, 1234, 98765, 4_500_000):
            self.assertLessEqual(len(fmt_compact(v)), len(fmt_bar(v)))

    def test_legend_rows_never_exceed_width_or_row_limit(self):
        for widths in ([60] * 3, [60] * 6, [200, 30], [500]):
            rows = flow_rows(widths, 130, 10, 2)
            self.assertLessEqual(len(rows), 2)
            for row in rows:
                if len(row) > 1:
                    i, x = row[-1]
                    self.assertLessEqual(x + widths[i], 130 + 1e-9)


if __name__ == "__main__":
    unittest.main()
