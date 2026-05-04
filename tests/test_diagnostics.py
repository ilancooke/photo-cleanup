import unittest
from pathlib import Path

from photo_dedupe.diagnostics import build_similarity_diagnostics, shortest_edge_path
from photo_dedupe.grouping import SimilarityEdge
from photo_dedupe.scoring import QualityMetrics


class DiagnosticsTests(unittest.TestCase):
    def test_two_image_cluster_reports_pair_distance(self) -> None:
        first = Path("first.jpg")
        second = Path("second.jpg")

        image_diagnostics, cluster_diagnostics = build_similarity_diagnostics(
            [[first, second]],
            [SimilarityEdge(first, second, 3)],
            {first: 0b0000, second: 0b0011},
            {
                first: QualityMetrics(1.0, 1, 0.5, 1.0, 0.4),
                second: QualityMetrics(2.0, 2, 0.5, 1.0, 0.8),
            },
        )

        self.assertEqual(image_diagnostics[first].nearest_neighbor_distance, 2)
        self.assertEqual(cluster_diagnostics["near_0001"].min_pair_distance, 2)
        self.assertEqual(cluster_diagnostics["near_0001"].max_pair_distance, 2)
        self.assertEqual(cluster_diagnostics["near_0001"].edge_count, 1)
        self.assertEqual(
            image_diagnostics[first].distance_to_best_quality,
            2,
        )

    def test_chained_cluster_can_show_larger_internal_drift(self) -> None:
        first = Path("first.jpg")
        second = Path("second.jpg")
        third = Path("third.jpg")

        _, cluster_diagnostics = build_similarity_diagnostics(
            [[first, second, third]],
            [
                SimilarityEdge(first, second, 1),
                SimilarityEdge(second, third, 1),
            ],
            {
                first: 0b0000,
                second: 0b0001,
                third: 0b0011,
            },
            {},
        )

        self.assertEqual(cluster_diagnostics["near_0001"].edge_count, 2)
        self.assertEqual(cluster_diagnostics["near_0001"].min_pair_distance, 1)
        self.assertEqual(cluster_diagnostics["near_0001"].max_pair_distance, 2)

    def test_shortest_edge_path_explains_connected_component_chain(self) -> None:
        first = Path("first.jpg")
        second = Path("second.jpg")
        third = Path("third.jpg")

        steps = shortest_edge_path(
            [
                SimilarityEdge(first, second, 10),
                SimilarityEdge(second, third, 11),
            ],
            first,
            third,
        )

        self.assertEqual(len(steps), 2)
        self.assertEqual(steps[0].left, first)
        self.assertEqual(steps[0].right, second)
        self.assertEqual(steps[0].distance, 10)
        self.assertEqual(steps[1].left, second)
        self.assertEqual(steps[1].right, third)
        self.assertEqual(steps[1].distance, 11)

    def test_shortest_edge_path_returns_empty_when_disconnected(self) -> None:
        first = Path("first.jpg")
        second = Path("second.jpg")
        third = Path("third.jpg")

        self.assertEqual(
            shortest_edge_path([SimilarityEdge(first, second, 10)], first, third),
            [],
        )


if __name__ == "__main__":
    unittest.main()
