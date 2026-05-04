import unittest
from pathlib import Path

from photo_dedupe.grouping import (
    component_membership_by_path,
    connected_components,
    near_duplicate_components,
)


class GroupingTests(unittest.TestCase):
    def test_connected_components_groups_linked_paths(self) -> None:
        first = Path("first.jpg")
        second = Path("second.jpg")
        third = Path("third.jpg")
        isolated = Path("isolated.jpg")

        components = connected_components(
            {
                first: {second},
                second: {first, third},
                third: {second},
                isolated: set(),
            }
        )

        self.assertEqual(
            components,
            [[first, second, third], [isolated]],
        )

    def test_near_duplicate_components_uses_transitive_matches(self) -> None:
        first = Path("first.jpg")
        second = Path("second.jpg")
        third = Path("third.jpg")
        far = Path("far.jpg")

        components = near_duplicate_components(
            {
                first: 0b0000,
                second: 0b0001,
                third: 0b0011,
                far: 0b1111,
            },
            threshold=1,
        )

        self.assertEqual(components, [[first, second, third]])

    def test_candidate_window_limits_filename_order_comparisons(self) -> None:
        first = Path("IMG_0001.HEIC")
        middle = Path("IMG_0002.HEIC")
        third = Path("IMG_0003.HEIC")

        components = near_duplicate_components(
            {
                first: 0b0000,
                middle: 0b1111,
                third: 0b0000,
            },
            threshold=0,
            candidate_window=1,
        )

        self.assertEqual(components, [])

    def test_candidate_window_zero_preserves_global_comparisons(self) -> None:
        first = Path("IMG_0001.HEIC")
        middle = Path("IMG_0002.HEIC")
        third = Path("IMG_0003.HEIC")

        components = near_duplicate_components(
            {
                first: 0b0000,
                middle: 0b1111,
                third: 0b0000,
            },
            threshold=0,
            candidate_window=0,
        )

        self.assertEqual(components, [[first, third]])

    def test_component_membership_by_path_assigns_stable_group_details(self) -> None:
        first = Path("first.jpg")
        second = Path("second.jpg")

        membership = component_membership_by_path([[first, second]], prefix="near")

        self.assertEqual(membership[first], ("near_0001", 2))
        self.assertEqual(membership[second], ("near_0001", 2))


if __name__ == "__main__":
    unittest.main()
