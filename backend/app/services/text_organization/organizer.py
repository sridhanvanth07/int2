"""Organize OCR regions into lines, blocks, and deterministic reading order."""

from dataclasses import dataclass
from statistics import median

from app.schemas.ocr import BoundingBox, OCRBlock, OCRLine, OCRRegion


@dataclass(frozen=True)
class TextOrganization:
    regions_in_reading_order: list[OCRRegion]
    lines: list[OCRLine]
    blocks: list[OCRBlock]


class TextOrganizer:
    """Use page-relative box geometry to group OCR regions without editing text."""

    def __init__(
        self,
        *,
        line_vertical_overlap: float = 0.45,
        line_center_tolerance: float = 0.35,
        column_gap_fraction: float = 0.12,
        block_gap_fraction: float = 0.04,
    ) -> None:
        self.line_vertical_overlap = line_vertical_overlap
        self.line_center_tolerance = line_center_tolerance
        self.column_gap_fraction = column_gap_fraction
        self.block_gap_fraction = block_gap_fraction

    def organize(
        self,
        regions: list[OCRRegion],
        *,
        page_number: int,
        width: int,
        height: int,
    ) -> TextOrganization:
        """Return grouped structures and a stable order; coordinates/text stay intact."""
        if page_number < 1 or width < 1 or height < 1:
            raise ValueError("page number and dimensions must be positive")
        if any(region.page_number != page_number for region in regions):
            raise ValueError("all regions must belong to the requested page")
        if not regions:
            return TextOrganization([], [], [])

        rows = self._group_visual_rows(regions)
        provisional = [
            group
            for row in rows
            for group in self._split_columns_within_row(row, width)
        ]
        line_heights = [self._bounds(group).y_max - self._bounds(group).y_min for group in provisional]
        typical_height = max(1.0, median(line_heights))
        ordered_groups = self._reading_order(provisional, width, typical_height)

        lines: list[OCRLine] = []
        line_region_groups: list[list[OCRRegion]] = []
        for order, group in enumerate(ordered_groups, start=1):
            ordered_regions = sorted(group, key=lambda region: (region.bounding_box.x_min, region.bounding_box.y_min))
            line_id = f"page-{page_number:04d}-line-{order:06d}"
            line = OCRLine(
                line_id=line_id,
                page_number=page_number,
                region_ids=[region.region_id for region in ordered_regions],
                bounding_box=self._bounds(ordered_regions),
                reading_order=order,
            )
            lines.append(line)
            line_region_groups.append(ordered_regions)

        block_groups = self._group_blocks(line_region_groups, width, height, typical_height)
        blocks: list[OCRBlock] = []
        for order, line_indexes in enumerate(block_groups, start=1):
            block_lines = [lines[index] for index in line_indexes]
            block_regions = [
                region
                for index in line_indexes
                for region in line_region_groups[index]
            ]
            blocks.append(
                OCRBlock(
                    block_id=f"page-{page_number:04d}-block-{order:06d}",
                    page_number=page_number,
                    line_ids=[line.line_id for line in block_lines],
                    bounding_box=self._bounds(block_regions),
                    reading_order=order,
                )
            )

        reading_regions = [region for group in line_region_groups for region in group]
        return TextOrganization(reading_regions, lines, blocks)

    def _group_visual_rows(self, regions: list[OCRRegion]) -> list[list[OCRRegion]]:
        ordered = sorted(
            regions,
            key=lambda region: (
                self._center_y(region),
                region.bounding_box.x_min,
                region.region_id,
            ),
        )
        rows: list[list[OCRRegion]] = []
        row_centers: list[float] = []
        for region in ordered:
            best_index: int | None = None
            best_distance = float("inf")
            for index, row in enumerate(rows):
                row_box = self._bounds(row)
                overlap = max(
                    0.0,
                    min(region.bounding_box.y_max, row_box.y_max)
                    - max(region.bounding_box.y_min, row_box.y_min),
                )
                min_height = min(
                    region.bounding_box.y_max - region.bounding_box.y_min,
                    row_box.y_max - row_box.y_min,
                )
                center_distance = abs(self._center_y(region) - row_centers[index])
                center_limit = self.line_center_tolerance * max(
                    region.bounding_box.y_max - region.bounding_box.y_min,
                    row_box.y_max - row_box.y_min,
                )
                if (min_height > 0 and overlap / min_height >= self.line_vertical_overlap) or center_distance <= center_limit:
                    if center_distance < best_distance:
                        best_distance = center_distance
                        best_index = index
            if best_index is None:
                rows.append([region])
                row_centers.append(self._center_y(region))
            else:
                rows[best_index].append(region)
                row_centers[best_index] = median(self._center_y(item) for item in rows[best_index])
        return sorted(rows, key=lambda row: (self._bounds(row).y_min, self._bounds(row).x_min))

    def _split_columns_within_row(self, row: list[OCRRegion], width: int) -> list[list[OCRRegion]]:
        ordered = sorted(row, key=lambda region: region.bounding_box.x_min)
        typical_height = median(
            region.bounding_box.y_max - region.bounding_box.y_min for region in ordered
        )
        max_inline_gap = max(typical_height * 3.5, width * 0.08)
        groups: list[list[OCRRegion]] = []
        for region in ordered:
            if not groups:
                groups.append([region])
                continue
            previous = self._bounds(groups[-1])
            gap = region.bounding_box.x_min - previous.x_max
            if gap > max_inline_gap:
                groups.append([region])
            else:
                groups[-1].append(region)
        return groups

    def _reading_order(
        self, groups: list[list[OCRRegion]], width: int, typical_height: float
    ) -> list[list[OCRRegion]]:
        if len(groups) <= 1:
            return groups
        starts = sorted(self._bounds(group).x_min for group in groups)
        split_threshold = max(width * self.column_gap_fraction, typical_height * 5)
        column_starts: list[float] = []
        column = 0
        previous_start: float | None = None
        for start in starts:
            if previous_start is not None and start - previous_start > split_threshold:
                column += 1
            if len(column_starts) <= column:
                column_starts.append(start)
            previous_start = start

        def key(group: list[OCRRegion]) -> tuple[float, float, float]:
            box = self._bounds(group)
            column_index = 0
            for index, start in enumerate(column_starts[1:], start=1):
                if box.x_min >= start - split_threshold / 2:
                    column_index = index
            return float(column_index), box.y_min, box.x_min

        return sorted(groups, key=key)

    def _group_blocks(
        self,
        line_groups: list[list[OCRRegion]],
        width: int,
        height: int,
        typical_line_height: float,
    ) -> list[list[int]]:
        if not line_groups:
            return []
        max_vertical_gap = max(typical_line_height * 2.5, height * self.block_gap_fraction)
        max_column_gap = max(width * self.column_gap_fraction, typical_line_height * 5)
        blocks: list[list[int]] = []
        for index, group in enumerate(line_groups):
            box = self._bounds(group)
            if not blocks:
                blocks.append([index])
                continue
            previous_index = blocks[-1][-1]
            previous = self._bounds(line_groups[previous_index])
            vertical_gap = box.y_min - previous.y_max
            horizontal_gap = max(0.0, max(box.x_min - previous.x_max, previous.x_min - box.x_max))
            x_overlap = max(0.0, min(box.x_max, previous.x_max) - max(box.x_min, previous.x_min))
            narrower_width = min(box.x_max - box.x_min, previous.x_max - previous.x_min)
            aligned = (narrower_width > 0 and x_overlap / narrower_width >= 0.25) or abs(
                box.x_min - previous.x_min
            ) <= width * 0.05
            if vertical_gap <= max_vertical_gap and horizontal_gap <= max_column_gap and aligned:
                blocks[-1].append(index)
            else:
                blocks.append([index])
        return blocks

    @staticmethod
    def _center_y(region: OCRRegion) -> float:
        return (region.bounding_box.y_min + region.bounding_box.y_max) / 2

    @staticmethod
    def _bounds(regions: list[OCRRegion]) -> BoundingBox:
        return BoundingBox(
            x_min=min(region.bounding_box.x_min for region in regions),
            y_min=min(region.bounding_box.y_min for region in regions),
            x_max=max(region.bounding_box.x_max for region in regions),
            y_max=max(region.bounding_box.y_max for region in regions),
        )
