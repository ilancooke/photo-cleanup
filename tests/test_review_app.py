import tempfile
import unittest
from pathlib import Path

from photo_dedupe.report import ImageReportRow
from photo_dedupe.thumbnails import is_path_inside
from review_app import AppState, create_app, group_rows_for_review


class ReviewAppTests(unittest.TestCase):
    def test_group_rows_for_review_uses_near_group_before_exact_group(self) -> None:
        row = _row(
            path=Path("image.jpg"),
            exact_duplicate_group="exact_1",
            near_duplicate_group="near_0001",
        )

        self.assertEqual(group_rows_for_review([row]), [("near_0001", [row])])

    def test_group_rows_for_review_skips_unclustered_images(self) -> None:
        clustered = _row(path=Path("clustered.jpg"), near_duplicate_group="near_0001")
        unclustered = _row(path=Path("unclustered.jpg"))

        self.assertEqual(
            group_rows_for_review([clustered, unclustered]),
            [("near_0001", [clustered])],
        )

    def test_is_path_inside_requires_resolved_child_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            child = root / "image.jpg"
            child.write_text("not really an image", encoding="utf-8")

            self.assertTrue(is_path_inside(child, root))
            self.assertFalse(is_path_inside(Path("/tmp/outside.jpg"), root))

    def test_index_renders_scan_form(self) -> None:
        app = create_app(state=AppState())
        app.testing = True

        response = app.test_client().get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Photo Dedupe Review", response.data)
        self.assertIn(b"Run Scan", response.data)


def _row(
    path: Path,
    exact_duplicate_group: str = "",
    near_duplicate_group: str = "",
) -> ImageReportRow:
    return ImageReportRow(
        path=path,
        file_size=1,
        width=1,
        height=1,
        timestamp="",
        sha256="sha",
        exact_duplicate_group=exact_duplicate_group,
        exact_duplicate_count=1,
        phash="hash",
        near_duplicate_group=near_duplicate_group,
        near_duplicate_count=1,
        sharpness=1.0,
        resolution=1,
        brightness=0.5,
        exposure_score=1.0,
        quality_score=1.0,
        recommended_delete=False,
        error=None,
    )


if __name__ == "__main__":
    unittest.main()
