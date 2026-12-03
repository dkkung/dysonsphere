"""Tests for dysonsphere._label_placement - the pure pixel-space label placement engine."""

import math

import pytest

from dysonsphere._label_placement import (
    _CircleObstacle,
    _estimate_text_size,
    _repel_labels,
    _sample_spread,
    _shortened_segment,
)


class TestSampleSpread:
    def test_returns_n_indices(self):
        assert len(_sample_spread([float(i) for i in range(10)], [0.0] * 10, 3)) == 3

    def test_n_ge_len_returns_all(self):
        assert sorted(_sample_spread([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], 5)) == [0, 1, 2]

    def test_n_le_zero_empty(self):
        assert _sample_spread([1.0, 2.0], [1.0, 2.0], 0) == []

    def test_deterministic(self):
        xs = [float(i) for i in range(20)]
        ys = [float((i * 7) % 20) for i in range(20)]
        assert _sample_spread(xs, ys, 5) == _sample_spread(xs, ys, 5)

    def test_spread_reaches_extremes(self):
        # an even spread over a line must include both ends
        idx = _sample_spread([float(i) for i in range(10)], [0.0] * 10, 3)
        assert 0 in idx and 9 in idx


class TestRepelLabelsObstacles:
    def test_attachment_slides_to_clear_a_point(self):
        # The middle of the facing edge is (10, 5), behind the obstacle; an inset edge slide is clear.
        segment = _shortened_segment(
            (0.0, 5.0), (15.0, 5.0), (10.0, 10.0), 0.0, 0.0, obstacles=[(5.0, 5.0)], point_radius=1.0
        )
        assert segment is not None
        assert segment[1] != (10.0, 5.0)

    def test_attachment_slides_for_circle_without_standard_points(self):
        nearest = _shortened_segment((0.0, 5.0), (15.0, 5.0), (10.0, 10.0), 0.0, 0.0)
        segment = _shortened_segment(
            (0.0, 5.0),
            (15.0, 5.0),
            (10.0, 10.0),
            0.0,
            0.0,
            obstacles=[],
            circle_obstacles=[_CircleObstacle((5.0, 5.0), 1.0)],
        )
        assert segment is not None and nearest is not None
        assert nearest[1] == (10.0, 5.0)
        assert segment[1] != nearest[1]

    @pytest.mark.parametrize("x, end_y", [(0.0, 2.5), (math.nextafter(1e-9, 0.0), 2.5), (1e-9, 0.0)])
    def test_circle_anchor_exclusion_is_strict(self, x, end_y):
        segment = _shortened_segment(
            (0.0, 0.0),
            (15.0, 2.5),
            (10.0, 10.0),
            0.0,
            0.0,
            circle_obstacles=[_CircleObstacle((x, 0.0), 20.0)],
        )
        assert segment == ((0.0, 0.0), (10.0, end_y))

    @pytest.mark.parametrize(
        "y, radius, end_y", [(6.0, 0.875, 5.0), (math.nextafter(6.0, 0.0), 0.875, 2.5), (12.0, 7.0, 2.5)]
    )
    def test_nearest_connector_uses_strict_circle_radius_plus_half_stroke(self, y, radius, end_y):
        segment = _shortened_segment(
            (0.0, 5.0), (15.0, 5.0), (10.0, 10.0), 0.0, 0.0, circle_obstacles=[_CircleObstacle((5.0, y), radius)]
        )
        assert segment == ((0.0, 5.0), (10.0, end_y))

    @pytest.mark.parametrize("y, end_y", [(1.5, 2.5), (math.nextafter(1.5, math.inf), 7.5)])
    def test_fallback_circle_hits_across_batches_preserve_strict_boundary_and_tie_order(self, y, end_y):
        # The first circle blocks the nearest line, leaving two slides of equal length. A circle
        # in a later batch either touches the first slide or blocks it, depending on y.
        circles = [_CircleObstacle((5.0, 5.0), 1.0)]
        circles.extend([_CircleObstacle((50.0, 50.0), 2.0)] * 1024)
        circles.append(_CircleObstacle((10.0, y), 0.875))
        segment = _shortened_segment((0.0, 5.0), (15.0, 5.0), (10.0, 10.0), 0.0, 0.0, circle_obstacles=circles)
        assert segment == ((0.0, 5.0), (10.0, end_y))

    def test_connector_circle_penalty_can_relocate_candidate(self):
        args = ([(20.0, 50.0)], [(24.0, 10.0)])
        plain = _repel_labels(
            *args,
            width=100,
            height=100,
            obstacles=[],
            point_radius=0,
            marker_gap=4,
            text_gap=1,
            always_show=True,
        )
        blocked = _repel_labels(
            *args,
            width=100,
            height=100,
            obstacles=[],
            point_radius=0,
            marker_gap=4,
            text_gap=1,
            always_show=True,
            connector_circle_obstacles=[_CircleObstacle((19.2, 45.0), 1.0)],
        )
        assert plain == [(20.0, 39.0)]
        assert blocked == [(20.0, 61.0)]

    def test_optional_line_obstacle_moves_text_without_changing_default(self):
        args = ([(50.0, 50.0)], [(30.0, 10.0)])
        default = _repel_labels(*args, width=100, height=100)
        assert default == _repel_labels(*args, width=100, height=100, line_obstacles=None)
        aware = _repel_labels(
            *args,
            width=100,
            height=100,
            line_obstacles=[((0.0, default[0][1]), (100.0, default[0][1]))],
        )
        assert abs(aware[0][1] - default[0][1]) > 5.0

    def test_obstacles_shift_placement(self):
        # background points near where the label would sit must push it off them
        anchor = [(150.0, 150.0)]
        size = [(20.0, 8.0)]
        obs = [(150.0, 150.0), (140.0, 138.0), (144.0, 140.0), (138.0, 142.0)]  # a cluster up-left
        shifted = _repel_labels(anchor, size, width=300, height=300, obstacles=obs)[0]
        # A different center is not required when the original seat is already clear. What matters
        # is that the visible label rectangle clears every full-data obstacle.
        assert all(abs(shifted[0] - x) >= 10.0 + 3.0 or abs(shifted[1] - y) >= 4.0 + 3.0 for x, y in obs)

    def test_labels_avoid_each_others_connectors(self):
        # two labels with nearby points: repel must keep each label off the OTHER's connector line
        anchors = [(150.0, 150.0), (156.0, 150.0)]
        sizes = [(30.0, 8.0), (30.0, 8.0)]
        pos = _repel_labels(anchors, sizes, width=400, height=400)
        hw, hh = 30 / 2 + 2, 8 / 2 + 2  # box half-size incl. padding

        def connector_crosses_box(anchor, label, box_center):
            ax, ay = anchor
            lx, ly = label
            vx, vy = lx - ax, ly - ay
            L2 = vx * vx + vy * vy
            t = 0.0 if L2 == 0 else min(1.0, max(0.0, ((box_center[0] - ax) * vx + (box_center[1] - ay) * vy) / L2))
            cx, cy = ax + t * vx, ay + t * vy
            return abs(box_center[0] - cx) < hw and abs(box_center[1] - cy) < hh

        assert not connector_crosses_box(anchors[0], pos[0], pos[1])
        assert not connector_crosses_box(anchors[1], pos[1], pos[0])


class TestRepelLabels:
    def test_text_estimate_accounts_for_monospace_bold_and_italic(self):
        ordinary = _estimate_text_size("iiii", 6)
        styled = _estimate_text_size("iiii", 6, font_family="Courier", font_weight=700, font_style="italic")
        assert styled[0] > ordinary[0]

    @pytest.mark.parametrize(
        ("anchor", "target"),
        [
            ((0.0, 22.0), (5.0, 20.0)),
            ((40.0, 22.0), (35.0, 20.0)),
            ((0.0, 18.0), (5.0, 20.0)),
            ((40.0, 18.0), (35.0, 20.0)),
            ((4.9, 14.0), (8.0, 17.0)),
            ((4.9, 26.0), (8.0, 23.0)),
        ],
    )
    def test_attachment_uses_edge_body_not_empty_corner(self, anchor, target):
        segment = _shortened_segment(anchor, (20.0, 20.0), (30.0, 6.0), 0.0, 0.0)
        assert segment is not None
        assert segment[1] == pytest.approx(target)

    @pytest.mark.parametrize(
        ("anchor", "target"),
        [
            ((0.0, 12.0), (5.0, 17.0)),
            ((40.0, 12.0), (35.0, 17.0)),
            ((0.0, 28.0), (5.0, 23.0)),
            ((40.0, 28.0), (35.0, 23.0)),
            ((0.0, 16.4), (5.0, 17.0)),
        ],
    )
    def test_diagonal_route_can_use_its_facing_corner(self, anchor, target):
        segment = _shortened_segment(anchor, (20.0, 20.0), (30.0, 6.0), 0.0, 0.0)
        assert segment is not None
        assert segment[1] == pytest.approx(target)

    def test_empty(self):
        assert _repel_labels([], [], width=100, height=100) == []

    def test_one_position_per_anchor(self):
        out = _repel_labels([(10.0, 10.0), (20.0, 20.0), (30.0, 30.0)], [(8.0, 4.0)] * 3, width=100, height=100)
        assert len(out) == 3

    def test_deterministic(self):
        anchors, sizes = [(50.0, 50.0)] * 5, [(10.0, 5.0)] * 5
        assert _repel_labels(anchors, sizes, width=100, height=100) == _repel_labels(
            anchors, sizes, width=100, height=100
        )

    def test_separates_coincident_anchors(self):
        # 5 labels stacked on one point must fan out (force-show, never dropped).
        out = _repel_labels([(150.0, 150.0)] * 5, [(12.0, 6.0)] * 5, width=300, height=300)
        dists = [math.dist(out[i], out[j]) for i in range(5) for j in range(i + 1, 5)]
        assert min(dists) > 1.0  # none coincide
        assert max(dists) > 12.0  # spread beyond a single label width

    def test_stays_in_panel(self):
        out = _repel_labels([(0.0, 0.0), (100.0, 100.0)], [(20.0, 10.0)] * 2, width=100, height=100)
        for x, y in out:
            assert 0 <= x <= 100
            assert 0 <= y <= 100

    def test_oversized_label_has_finite_fallback(self):
        assert _repel_labels([(5.0, 5.0)], [(200.0, 80.0)], width=20, height=10) == [(10.0, 5.0)]
