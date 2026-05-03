import unittest
from pathlib import Path

from photo_dedupe.scoring import QualityMetrics, recommend_deletes_by_cluster


class ScoringTests(unittest.TestCase):
    def test_recommend_deletes_by_cluster_keeps_highest_quality_score(self) -> None:
        first = Path("first.jpg")
        second = Path("second.jpg")
        third = Path("third.jpg")

        recommendations = recommend_deletes_by_cluster(
            [[first, second, third]],
            {
                first: QualityMetrics(10.0, 100, 0.5, 1.0, 0.25),
                second: QualityMetrics(20.0, 200, 0.5, 1.0, 0.75),
                third: QualityMetrics(30.0, 300, 0.5, 1.0, 0.50),
            },
        )

        self.assertTrue(recommendations[first])
        self.assertFalse(recommendations[second])
        self.assertTrue(recommendations[third])


if __name__ == "__main__":
    unittest.main()
