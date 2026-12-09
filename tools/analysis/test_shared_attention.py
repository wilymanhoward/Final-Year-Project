"""Tests for shared_attention.py: python -I -m unittest discover -s tools/analysis"""
import json
import math
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shared_attention as sa   # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HEADER = ("session_time_s,utc_time,row_type,event,detail,pair_code,participant_id,condition,case,head_x,head_y,head_z,"
          "head_qx,head_qy,head_qz,head_qw,head_yaw_deg,head_pitch_deg,lhand_x,lhand_y,lhand_z,rhand_x,rhand_y,rhand_z,"
          "frame_dt_ms")
K1, K2, K4 = (-0.65, 1.5, 1.81), (1.81, 0.7575, 0.56), (-1.81, 0.754, -0.94)
BOARD_POINT = (0.1, 1.35, -2.19)
HOST_HEAD, CLIENT_HEAD = (0.0, 1.6, 0.0), (0.6, 1.6, 0.2)
LAG = 0.15   # the client's session clock runs this far behind the host's


def look(head, point):
    """Head quaternion (Unity Euler(-pitch, yaw, 0)) pointing from head to point."""
    d = sa.sub(point, head)
    yaw, pitch = math.atan2(d[0], d[2]), math.atan2(d[1], math.hypot(d[0], d[2]))
    hx, hy = -pitch / 2, yaw / 2
    return (math.cos(hy) * math.sin(hx), math.sin(hy) * math.cos(hx), -math.sin(hy) * math.sin(hx),
            math.cos(hy) * math.cos(hx))


def write_run(path, pid, head, gaze, lag, placement, event_lags=None, extra=(), skip=lambda t: False):
    """One fake run: 80 samples at 10 Hz (host time 0.02 .. 7.92), gaze(t) = point looked at (host time)."""
    rows = []

    def row(t, kind, ev="", det="", q=(0, 0, 0, 1)):
        rows.append((t, ",".join([f"{t:.3f}", "2026-12-09T00:00:00.000Z", kind, ev, det, "T01", pid, "B", "X",
                                  f"{head[0]:.4f}", f"{head[1]:.4f}", f"{head[2]:.4f}"] + [f"{v:.6f}" for v in q]
                                 + ["0", "0", "", "", "", "", "", "", "13.9"])))
    row(0.0, "event", "session_start", f"time_cap_s=900;placement={placement};team=1;self={pid}")
    row(0.001, "event", "board_order", "left_to_right=X_kumar|X_grace|X_lena|X_aiman")   # local row: must not set the offset
    for cid, p in (("X_K1", K1), ("X_K2", K2), ("X_K4", K4)):
        row(0.002, "object", "clue_pose", f"{cid};x={p[0]};y={p[1]};z={p[2]};qx=0;qy=0;qz=0;qw=1;held=0")
    for i, ev in enumerate(("clue_found", "clue_tagged", "board_suspect")):
        row(1.0 + i - (event_lags[i] if event_lags else lag), "event", ev, f"X_K{i + 1};by=P1")
    for t, ev in extra:
        row(t, "event", ev, "")
    for i in range(80):
        t = 0.02 + i * 0.1
        if not skip(t) and t - lag > 0.01:   # nothing before the headset's own session_start
            row(t - lag, "sample", q=look(head, gaze(t)))
    row(8.0 - lag, "event", "session_end", "reason=Submitted")
    rows.sort(key=lambda r: r[0])
    with open(path, "w", newline="\n", encoding="utf-8") as fh:
        fh.write(HEADER + "\n" + "\n".join(r[1] for r in rows) + "\n")


# Script (host time): 0-3 s both look at the keypad K1; 3-5 s host K2, client K4; 5-6 s host looks at the client's
# head, client K4; 6-8 s both at the board, but the client's headset is off from 7 s. The host has no samples
# between 4.02 and 4.52 s (a 0.5 s gap), so its first sample after the gap (4.52) is dropped too. The client starts
# 0.15 s later, so the host's first two samples (0.02, 0.12) are before the window.
def host_gaze(t):
    return K1 if t < 3 else K2 if t < 5 else CLIENT_HEAD if t < 6 else BOARD_POINT


def client_gaze(t):
    return K1 if t < 3 else K4 if t < 6 else BOARD_POINT


def host_gap(t):
    return 4.05 < t < 4.5


class SyntheticTeamRun(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        d = cls.dir.name
        cls.host = os.path.join(d, "T01_P1_B_X_20261209_100000.csv")
        cls.client = os.path.join(d, "T01_P2_B_X_20261209_100001.csv")
        write_run(cls.host, "P1", HOST_HEAD, host_gaze, 0.0, "auto_anchor", skip=host_gap)
        write_run(cls.client, "P2", CLIENT_HEAD, client_gaze, LAG, "shared_anchor",
                  extra=[(7.0 - LAG, "hmd_unmounted"), (9.0, "hmd_mounted")])
        cls.warnings = []
        cls.rows = {r["threshold_deg"]: r for r in sa.analyse(cls.host, cls.client, warn=cls.warnings.append)}
        cls.r = cls.rows[10.0]

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_clock_offset_from_shared_events_only(self):
        self.assertAlmostEqual(self.r["clock_offset_s"], LAG, places=6)
        self.assertEqual(self.r["offset_events"], 3)
        self.assertEqual(self.r["offset_spread_s"], 0.0)
        self.assertEqual(self.warnings, [])

    def test_valid_pairs_exclude_gap_and_headset_off(self):
        # 80 samples - 2 before the client started - 4 missing in the gap - 1 after the gap
        # - 10 while the client's headset is off (7.02 .. 7.92)
        self.assertEqual(self.r["valid_pairs"], 63)

    def test_shared_proportion_and_objects(self):
        self.assertAlmostEqual(self.r["shared_prop"], round(38 / 63, 4))          # 28 on K1 + 10 on the board
        self.assertEqual(self.r["shared_s_by_object"], "X_K1=2.8|board=1.0")
        self.assertAlmostEqual(self.r["shared_prop_no_board"], round(28 / 63, 4))

    def test_on_target_partner_and_chance(self):
        self.assertAlmostEqual(self.r["host_on_target"], round(53 / 63, 4))       # all but the 10 partner samples
        self.assertAlmostEqual(self.r["client_on_target"], 1.0)
        self.assertAlmostEqual(self.r["host_on_partner"], round(10 / 63, 4))
        self.assertEqual(self.r["client_on_partner"], 0.0)
        self.assertAlmostEqual(self.r["chance_prop"], round((28 * 28 + 10 * 10) / 63 ** 2, 4))

    def test_shared_minus_chance(self):
        chance = (28 * 28 + 10 * 10) / 63 ** 2
        self.assertAlmostEqual(self.r["shared_minus_chance"], round(38 / 63 - chance, 4))
        self.assertAlmostEqual(self.r["shared_minus_chance_no_board"], round(28 / 63 - 28 * 28 / 63 ** 2, 4))

    def test_episodes(self):
        self.assertEqual(self.r["episodes"], 2)                                    # K1 2.8 s, board 1.0 s
        self.assertAlmostEqual(self.r["episode_mean_s"], 1.9)
        self.assertAlmostEqual(self.r["episodes_per_min"], round(2 / (6.3 / 60), 2))

    def test_partner_distance(self):
        self.assertAlmostEqual(self.r["partner_distance_horizontal_m"], round(math.hypot(0.6, 0.2), 3))

    def test_all_thresholds_reported(self):
        self.assertEqual(sorted(self.rows), [7.0, 10.0, 15.0])
        for r in self.rows.values():
            self.assertEqual(r["shared_s_by_object"], "X_K1=2.8|board=1.0")

    def test_folder_mode_finds_host_by_shared_anchor(self):
        self.assertEqual(sa.find_team_runs(self.dir.name), [(self.host, self.client)])

    def test_folder_mode_skips_synthetic_runs(self):
        meta = self.host[:-4] + "_meta.json"
        with open(meta, "w", encoding="utf-8") as fh:
            json.dump({"synthetic": True}, fh)
        try:
            self.assertEqual(sa.find_team_runs(self.dir.name), [])
            self.assertEqual(len(sa.find_team_runs(self.dir.name, synthetic=True)), 1)
        finally:
            os.remove(meta)


class OffsetSpreadWarning(unittest.TestCase):
    def test_warns_above_0_1_s(self):
        with tempfile.TemporaryDirectory() as d:
            h, c = os.path.join(d, "h.csv"), os.path.join(d, "c.csv")
            write_run(h, "P1", HOST_HEAD, host_gaze, 0.0, "auto_anchor")
            write_run(c, "P2", CLIENT_HEAD, client_gaze, LAG, "shared_anchor", event_lags=(0.10, 0.15, 0.30))
            warnings = []
            r = sa.analyse(h, c, thresholds=(10.0,), warn=warnings.append)[0]
        self.assertAlmostEqual(r["clock_offset_s"], 0.15)
        self.assertAlmostEqual(r["offset_spread_s"], 0.2)
        self.assertEqual(len(warnings), 1)
        self.assertIn("spread 0.200 s", warnings[0])


class ZoneRectangles(unittest.TestCase):
    """Zones use the nearest point of their floor rectangle, not a bounding sphere."""

    def zone_angle(self, zid, head, point):
        measure = dict(sa.targets_for(zid[0]))[zid]
        d = sa.sub(point, head)
        n = sa.norm(d)
        return measure(None, 0.0, head, (d[0] / n, d[1] / n, d[2] / n))

    def test_looking_at_the_end_of_the_long_footprint_trail(self):
        # Y_Z2: 0.45 x 2.2 m at (-1.25, -0.25), turned 13.4 deg; its far end is ~1.07 m from the centre
        a = math.radians(13.4)
        end = (-1.25 + 1.0 * math.sin(a), 0.0, -0.25 + 1.0 * math.cos(a))
        angle, dist = self.zone_angle("Y_Z2", (0.5, 1.6, 0.5), end)
        self.assertAlmostEqual(angle, 0.0, places=6)
        self.assertAlmostEqual(dist, sa.norm(sa.sub(end, (0.5, 1.6, 0.5))), places=6)

    def test_beside_the_trail_is_not_the_zone(self):
        # 0.8 m to the side of the trail's middle (0.575 m off its edge): the old bounding sphere (r 1.15 m) counted
        # this as looking at the zone; the rectangle doesn't, even at the widest threshold (15 deg)
        a = math.radians(13.4)
        head = (0.0, 1.6, -0.5)
        beside = (-1.25 + 0.8 * math.cos(a), 0.0, -0.25 - 0.8 * math.sin(a))
        angle, _ = self.zone_angle("Y_Z2", head, beside)
        self.assertGreater(angle, 15.0)
        d = sa.sub(beside, head)
        f = tuple(x / sa.norm(d) for x in d)
        self.assertEqual(sa.effective_angle(head, f, (-1.25, 0.0, -0.25), sa.half_diagonal((0.45, 2.2)))[0], 0.0)

    def test_ray_above_the_horizon_does_not_hit_a_floor_zone(self):
        head = (0.0, 1.6, 0.0)
        angle, _ = self.zone_angle("X_Z1", head, (-1.24, 2.5, 1.47))   # straight over the broken glass
        self.assertGreater(angle, 15.0)


class EpisodeRules(unittest.TestCase):
    def test_one_missing_sample_is_bridged_two_are_not(self):
        t = [round(i * 0.1, 3) for i in range(30)]
        lab = ["A"] * 4 + [None] + ["A"] * 4 + [None, None] + ["A"] * 6 + [None] * 15
        eps = sa.episodes(t, lab)
        self.assertEqual([(e[0], e[3]) for e in eps], [("A", 0.9), ("A", 0.6)])

    def test_shorter_than_half_a_second_is_dropped(self):
        t = [round(i * 0.1, 3) for i in range(10)]
        self.assertEqual(sa.episodes(t, ["A"] * 4 + [None] * 6), [])
        self.assertEqual(len(sa.episodes(t, ["A"] * 5 + [None] * 5)), 1)


class CaseSpecsSync(unittest.TestCase):
    """The geometry table in shared_attention.py must match the C# source it was transcribed from."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(REPO, "Assets/_Project/Scripts/Core/CaseSpecs.cs"), encoding="utf-8") as fh:
            cls.specs = fh.read()
        with open(os.path.join(REPO, "Assets/_Project/Editor/CaseSceneTool.cs"), encoding="utf-8") as fh:
            cls.tool = fh.read()

    def layout(self, name):
        block = re.search(rf"Dictionary<ClueSlot, Spot> {name} = .*?\}};", self.specs, re.S).group(0)
        return {m[0]: (float(m[1]), float(m[2]), m[3]) for m in
                re.findall(r"ClueSlot\.(\w+), new Spot\(([-\d.]+)f, ([-\d.]+)f, HeightBand\.(\w+)", block)}

    def test_clue_spots(self):
        for prefix, name in (("X_", "Layout"), ("Y_", "LayoutY")):
            for slot, (x, z, band) in self.layout(name).items():
                self.assertEqual(sa.CLUES[prefix + slot][:3], (x, z, band), prefix + slot)

    def test_clue_sizes(self):
        sizes = re.findall(r'\{ "(\w+)", new Vector3\(([-\d.]+)f, ([-\d.]+)f, ([-\d.]+)f\) \}', self.tool)
        self.assertEqual(len(sizes), 14)
        for cid, x, y, z in sizes:
            quad = cid.endswith(("K1", "R3"))
            self.assertEqual(sa.CLUES[cid][3], (float(x), float(y), 0 if quad else float(z)), cid)

    def test_zones(self):
        consts = {k: float(v) for k, v in re.findall(r"(YBody\w*) = ([-\d.]+)f", self.specs)}
        found = {}
        for zid, x, z, w, d, yaw in re.findall(r'Id = prefix \+ "(Z\d)", Name = \w+, X = ([-\d.]+)f, Z = ([-\d.]+)f, '
                                               r'Width = ([-\d.]+)f, Depth = ([-\d.]+)f, Yaw = ([-\d.]+)f', self.specs):
            found["X_" + zid] = tuple(float(v) for v in (x, z, w, d, yaw))
        for zid, x, z, w, d, yaw in re.findall(r'Id = "(Y_Z\d)", Name = "[^"]*", X = ([^,]+), Z = ([^,]+), '
                                               r'Width = ([-\d.]+)f, Depth = ([-\d.]+)f, Yaw = ([-\d.]+)f', self.specs):
            ev = lambda e: eval(re.sub(r"(\d)f\b", r"\1", e), {"__builtins__": {}}, consts)   # our own C# constants
            found[zid] = (ev(x), ev(z), float(w), float(d), float(yaw))
        self.assertEqual(sorted(found), sorted(sa.ZONES))
        for zid, spec in found.items():
            for a, b in zip(sa.ZONES[zid], spec):
                self.assertAlmostEqual(a, b, places=6, msg=zid)

    def test_board(self):
        for x, z in re.findall(r"BoardX = ([-\d.]+)f, BoardZ = ([-\d.]+)f", self.specs):
            self.assertEqual((float(x), float(z)), (sa.BOARD["x"], sa.BOARD["z"]))


if __name__ == "__main__":
    unittest.main()
