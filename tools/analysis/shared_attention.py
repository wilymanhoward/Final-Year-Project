"""Shared head-gaze attention for team runs, computed offline from the two headsets' run CSVs (no app logging changes).

Usage (from the repo root):
    python -I tools/analysis/shared_attention.py HOST.csv CLIENT.csv [--out out.csv] [--thresholds 10,7,15]
    python -I tools/analysis/shared_attention.py --folder StudyData [--out out.csv] [--synthetic]
Tests: python -I -m unittest discover -s tools/analysis

Method (thesis wording): the proportion of active team time in which both partners' head-direction rays pass within
N degrees of the same task object, with the two headsets' samples paired within 50 ms. N = 10 (main), 7 and 15.
Quest 3 has no eye tracking, so the ray is the forward vector of the logged head (CenterEyeAnchor) rotation.

1. Clock offset: median(host - client) session_time_s over the host-applied state events both files log
   (clue_found/tagged/untagged, board_suspect/evidence, answer_submitted; k-th occurrence matched to k-th). Rows each
   headset writes for itself at its own start (board_order, depth_occlusion, ...) are not used: they would pull the
   offset to 0. utc_time is not used: the headsets' wall clocks were ~0.85 s apart in run G03. Spread = max - min of
   the differences; a warning is printed above 0.1 s, or when fewer than 3 events were matched.
2. Pairs: client times + offset; each host sample paired with the nearest client sample within 50 ms, unpaired dropped.
   Excluded: either headset off (hmd_unmounted..hmd_mounted), a sample that follows a gap > 0.25 s on its own headset
   (app pause or hitch: the pose after it may be stale), samples without a head pose, anything outside
   [later session_start, first session_end].
3. Target per partner and sample: the task object with the smallest effective angle <= N and distance <= 3 m, else
   "none". Objects (CaseRoot-local, from CaseSpecs.cs / CaseSceneTool.ClueSize):
     - 7 clues at each headset's own latest clue_pose (fallback: the CaseSpecs spot) and the evidence board's card area
       (1.10 x 0.74 m, centre 1.30 m high at BoardX/BoardZ): angle to the centre minus the angular radius asin(r / d),
       r = half diagonal (bounding sphere); distance = to the centre,
     - the 3 exclusion zones: angle to the nearest point of the zone's floor rectangle (where the ray meets the floor,
       clamped into the rectangle); distance = to that point. A sphere would be far too big for the 2.2 m Y footprints.
   If the partner's head (r 12 cm) is the nearest object within N, the label is "partner" (never shared).
4. Per run and threshold: mean horizontal (floor-plane) head-to-head distance, shared proportion, each partner's
   on-target proportion (any object), chance level (sum over objects of p_host * p_client), shared_minus_chance (the
   primary measure, thesis H4b; also without the board), episodes (runs of the same shared
   object, a single missing sample bridged, kept if >= 0.5 s): count, mean duration, per minute; valid paired samples;
   clock offset. Extra columns: the same without the board (where the pair stands together to submit), on-partner
   proportions, shared seconds per object.

Standard library only. Runs whose meta JSON says "synthetic": true are skipped in --folder mode unless --synthetic.
"""
import argparse
import bisect
import csv
import json
import math
import os
import re
import statistics
import sys
from collections import defaultdict

DEFAULT_THRESHOLDS = (10.0, 7.0, 15.0)
MAX_DIST = 3.0
PAIR_TOLERANCE = 0.05
GAP = 0.25
SPREAD_WARN = 0.1
PARTNER_RADIUS = 0.12
MIN_EPISODE = 0.5
SAMPLE_DT = 0.1
SHARED_EVENTS = {"clue_found", "clue_tagged", "clue_untagged", "board_suspect", "board_evidence", "answer_submitted"}
RUN_NAME = re.compile(r"^([A-Za-z0-9\-]+)_([A-Za-z0-9\-]+)_([AB])_([XY])_(\d{8}_\d{6})$")

# ---- Geometry, transcribed from Assets/_Project/Scripts/Core/CaseSpecs.cs and Editor/CaseSceneTool.cs (ClueSize).
# test_shared_attention.CaseSpecsSync checks these against the C# source.
BOARD = {"x": 0.0, "y": 1.30, "z": -2.19, "half_w": 0.55, "half_h": 0.37}   # BoardX/BoardZ, canvas 1100 x 740 mm
HEIGHT = {"Floor": 0.0, "Table": 0.75, "Eye": 1.5}   # band heights, only for the fallback clue position
CLUES = {   # id: (x, z, band, box size) - box size: quads (K1, R3) use x/y only
    "X_K1": (-0.65, 1.81, "Eye", (0.12, 0.18, 0)), "X_K2": (1.81, 0.56, "Table", (0.23, 0.015, 0.32)),
    "X_K3": (-0.69, 1.61, "Floor", (0.10, 0.105, 0.08)), "X_K4": (-1.81, -0.94, "Table", (0.21, 0.008, 0.297)),
    "X_R1": (-0.51, 1.99, "Floor", (0.18, 0.04, 0.10)), "X_R2": (2.04, -1.91, "Floor", (0.17, 0.008, 0.13)),
    "X_R3": (-2.20, 0.31, "Eye", (0.10, 0.10, 0)),
    "Y_K1": (-1.50, 2.35, "Eye", (0.20, 0.20, 0)), "Y_K2": (1.81, 0.56, "Table", (0.21, 0.03, 0.29)),
    "Y_K3": (0.35, 0.88, "Floor", (0.14, 0.012, 0.09)), "Y_K4": (1.81, -0.94, "Table", (0.21, 0.008, 0.297)),
    "Y_R1": (0.45, 2.15, "Floor", (0.20, 0.045, 0.045)), "Y_R2": (-2.00, -1.85, "Floor", (0.13, 0.008, 0.08)),
    "Y_R3": (-2.20, 0.31, "Eye", (0.12, 0.12, 0)),
}
ZONES = {   # id: (x, z, width, depth, yaw deg)
    "X_Z1": (-1.24, 1.47, 0.36, 0.40, 0.0), "X_Z2": (1.81, 1.33, 0.40, 0.50, 0.0), "X_Z3": (1.36, -1.78, 0.35, 0.90, -32.0),
    "Y_Z1": (-0.90, 1.25, 0.60, 0.60, 0.0), "Y_Z2": (-1.25, -0.25, 0.45, 2.20, 13.4), "Y_Z3": (1.55, 1.45, 0.45, 0.45, 0.0),
}


def half_diagonal(size):
    return 0.5 * math.sqrt(sum(s * s for s in size))


def targets_for(case):
    """[(id, measure)] with measure(run, t, head, fwd) -> (effective angle in degrees, distance)."""
    def sphere(centre, radius):
        return lambda run, t, head, fwd: effective_angle(head, fwd, centre, radius)

    def clue(cid, radius):
        return lambda run, t, head, fwd: effective_angle(head, fwd, run.clue_pos(cid, t), radius)

    def zone(x, z, w, d, yaw):
        a = math.radians(yaw)   # Unity yaw: local x -> (cos, 0, -sin), local z -> (sin, 0, cos)
        u, v = (math.cos(a), 0.0, -math.sin(a)), (math.sin(a), 0.0, math.cos(a))
        return lambda run, t, head, fwd: floor_rect_angle(head, fwd, (x, 0.0, z), u, v, w / 2, d / 2)

    out = [("board", sphere((BOARD["x"], BOARD["y"], BOARD["z"]), math.hypot(BOARD["half_w"], BOARD["half_h"])))]
    out += [(zid, zone(*spec)) for zid, spec in ZONES.items() if zid.startswith(case + "_")]
    out += [(cid, clue(cid, half_diagonal(spec[3]))) for cid, spec in CLUES.items() if cid.startswith(case + "_")]
    return out


# ---- vector helpers ----

def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a):
    return math.sqrt(dot(a, a))


def forward(q):   # q * (0,0,1), same formula as CsvFormatter.HeadAngles
    x, y, z, w = q
    return (2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y))


def effective_angle(head, fwd, centre, radius):
    """(angle in degrees between the ray and the object's bounding sphere, distance to the centre)."""
    d = sub(centre, head)
    dist = norm(d)
    if dist <= radius:
        return 0.0, dist
    cos = max(-1.0, min(1.0, dot(fwd, d) / (norm(fwd) * dist)))
    return max(0.0, math.degrees(math.acos(cos)) - math.degrees(math.asin(radius / dist))), dist


def floor_rect_angle(head, fwd, centre, u, v, hu, hv):
    """(angle in degrees from the ray to the nearest point of a floor rectangle, distance to that point). The point is
    where the ray meets the floor, clamped into the rectangle; a ray that doesn't reach the floor uses the point on the
    ray as far away as the centre, dropped onto the floor."""
    if fwd[1] < -1e-6:
        s = -head[1] / fwd[1]
    else:
        s = norm(sub(centre, head))
    p = (head[0] + fwd[0] * s, 0.0, head[2] + fwd[2] * s)
    rel = sub(p, centre)
    a = max(-hu, min(hu, dot(rel, u)))
    b = max(-hv, min(hv, dot(rel, v)))
    q = (centre[0] + a * u[0] + b * v[0], 0.0, centre[2] + a * u[2] + b * v[2])
    d = sub(q, head)
    dist = norm(d)
    cos = max(-1.0, min(1.0, dot(fwd, d) / (norm(fwd) * dist))) if dist > 1e-9 else 1.0
    return math.degrees(math.acos(cos)), dist


# ---- reading one run ----

class Run:
    def __init__(self, path):
        self.path = path
        self.samples = []            # (t, head, forward)
        self.clues = defaultdict(list)   # id -> [(t, pos)]
        self.events = []             # (event, detail, t)
        self.hmd_off = []            # (from, to)
        self.start = 0.0
        self.end = None
        self.case = ""
        self.participant = ""
        self.pair = ""
        self.placement = ""
        off_since = None
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                t = float(r["session_time_s"])
                kind, ev = r["row_type"], r["event"]
                if not self.case:
                    self.case, self.participant, self.pair = r["case"], r["participant_id"], r["pair_code"]
                if kind == "sample":
                    if r["head_qw"]:
                        head = (float(r["head_x"]), float(r["head_y"]), float(r["head_z"]))
                        q = (float(r["head_qx"]), float(r["head_qy"]), float(r["head_qz"]), float(r["head_qw"]))
                        self.samples.append((t, head, forward(q)))
                elif kind == "object" and ev == "clue_pose":
                    parts = r["detail"].split(";")
                    kv = dict(p.split("=", 1) for p in parts[1:])
                    self.clues[parts[0]].append((t, (float(kv["x"]), float(kv["y"]), float(kv["z"]))))
                elif kind == "event":
                    if ev in SHARED_EVENTS:
                        self.events.append((ev, r["detail"], t))
                    elif ev == "session_start":
                        self.start = t
                        m = re.search(r"placement=([^;]*)", r["detail"])
                        self.placement = m.group(1) if m else ""
                    elif ev == "hmd_unmounted" and off_since is None:
                        off_since = t
                    elif ev == "hmd_mounted" and off_since is not None:
                        self.hmd_off.append((off_since, t))
                        off_since = None
                    elif ev == "session_end" and self.end is None:
                        self.end = t
        if off_since is not None:
            self.hmd_off.append((off_since, math.inf))
        if self.end is None:
            self.end = self.samples[-1][0] if self.samples else 0.0
        self._clue_times = {k: [p[0] for p in v] for k, v in self.clues.items()}
        times = [s[0] for s in self.samples]
        self.after_gap = {i for i in range(1, len(times)) if times[i] - times[i - 1] > GAP}

    def clue_pos(self, cid, t):
        track = self.clues.get(cid)
        if not track:
            x, z, band, _ = CLUES[cid]
            return (x, HEIGHT[band], z)
        i = bisect.bisect_right(self._clue_times[cid], t) - 1
        return track[max(i, 0)][1]

    def off_at(self, t):
        return any(a <= t <= b for a, b in self.hmd_off)


def clock_offset(host, client):
    """(median, spread = max - min, n) of host - client session_time over matched state events."""
    def keyed(run):
        seen, out = defaultdict(int), {}
        for ev, det, t in run.events:
            out[(ev, det, seen[(ev, det)])] = t
            seen[(ev, det)] += 1
        return out
    kh, kc = keyed(host), keyed(client)
    diffs = [kh[k] - kc[k] for k in kh if k in kc]
    if not diffs:
        return 0.0, math.nan, 0
    return statistics.median(diffs), max(diffs) - min(diffs), len(diffs)


def pair_samples(host, client, offset):
    """[(t, host sample, client sample)] inside the window, both worn, not right after a gap, within 50 ms."""
    ct = [s[0] + offset for s in client.samples]
    lo = max(host.start, client.start + offset)
    hi = min(host.end, client.end + offset)
    pairs = []
    for i, hs in enumerate(host.samples):
        t = hs[0]
        if t < lo or t > hi or i in host.after_gap or host.off_at(t):
            continue
        k = bisect.bisect_left(ct, t)
        best = min((j for j in (k - 1, k) if 0 <= j < len(ct)), key=lambda j: abs(ct[j] - t), default=None)
        if best is None or abs(ct[best] - t) > PAIR_TOLERANCE or best in client.after_gap \
                or client.off_at(client.samples[best][0]):
            continue
        pairs.append((t, hs, client.samples[best]))
    return pairs


def label(run, sample, partner_head, targets, threshold):
    t, head, fwd = sample
    best, best_a = "none", threshold
    for tid, measure in targets:
        a, d = measure(run, t, head, fwd)
        if a <= best_a and d <= MAX_DIST:
            best, best_a = tid, a
    a, d = effective_angle(head, fwd, partner_head, PARTNER_RADIUS)
    if a <= best_a and d <= MAX_DIST:
        best = "partner"
    return best


def episodes(times, shared):
    """[(object, start, end, duration)] of runs of the same shared object, one missing sample bridged, >= 0.5 s."""
    found, cur, start, last = [], None, None, None
    for t, lab in zip(times, shared):
        if cur is not None and t - last > 2 * SAMPLE_DT + 0.05:
            found.append((cur, start, last))
            cur = None
        if lab is None:
            continue
        if lab == cur:
            last = t
        else:
            if cur is not None:
                found.append((cur, start, last))
            cur, start, last = lab, t, t
    if cur is not None:
        found.append((cur, start, last))
    return [(o, s, e, round(e - s + SAMPLE_DT, 3)) for o, s, e in found if e - s + SAMPLE_DT >= MIN_EPISODE - 1e-9]


def analyse(host_path, client_path, thresholds=DEFAULT_THRESHOLDS, warn=print):
    host, client = Run(host_path), Run(client_path)
    offset, spread, n_events = clock_offset(host, client)
    if n_events == 0:
        warn(f"WARNING {os.path.basename(host_path)}: no shared events, clock offset assumed 0")
    elif n_events < 3:
        warn(f"WARNING {os.path.basename(host_path)}: only {n_events} shared event(s) set the clock offset - check it")
    elif spread > SPREAD_WARN:
        warn(f"WARNING {os.path.basename(host_path)}: clock offset spread {spread:.3f} s > {SPREAD_WARN} s "
             f"({n_events} events)")
    pairs = pair_samples(host, client, offset)
    targets = targets_for(host.case)
    n = len(pairs)
    distance = statistics.mean(math.hypot(h[1][0] - c[1][0], h[1][2] - c[1][2]) for _, h, c in pairs) if n else math.nan
    rows = []
    for th in thresholds:
        lh = [label(host, h, c[1], targets, th) for _, h, c in pairs]
        lc = [label(client, c, h[1], targets, th) for _, h, c in pairs]
        shared = [a if a == b and a not in ("none", "partner") else None for a, b in zip(lh, lc)]
        objects = {x for x in lh + lc if x not in ("none", "partner")}
        ph = {o: lh.count(o) / n for o in objects} if n else {}
        pc = {o: lc.count(o) / n for o in objects} if n else {}
        eps = episodes([p[0] for p in pairs], shared)
        minutes = n * SAMPLE_DT / 60
        per_obj = defaultdict(int)
        for s in shared:
            if s:
                per_obj[s] += 1
        prop = lambda k: round(k / n, 4) if n else ""
        n_shared = sum(1 for s in shared if s)
        n_shared_nb = sum(1 for s in shared if s and s != "board")
        chance = sum(ph[o] * pc[o] for o in objects)
        chance_nb = sum(ph[o] * pc[o] for o in objects if o != "board")
        rows.append({
            "pair": host.pair, "case": host.case, "host": host.participant, "client": client.participant,
            "threshold_deg": th,
            "valid_pairs": n,
            "valid_s": round(n * SAMPLE_DT, 1),
            "clock_offset_s": round(offset, 3),
            "offset_spread_s": round(spread, 3) if n_events else "",
            "offset_events": n_events,
            "partner_distance_horizontal_m": round(distance, 3) if n else "",
            "shared_prop": prop(sum(1 for s in shared if s)),
            "chance_prop": round(sum(ph[o] * pc[o] for o in objects), 4) if n else "",
            "shared_minus_chance": round(n_shared / n - chance, 4) if n else "",   # primary measure (H4b)
            "host_on_target": prop(sum(1 for x in lh if x not in ("none", "partner"))),
            "client_on_target": prop(sum(1 for x in lc if x not in ("none", "partner"))),
            "episodes": len(eps),
            "episode_mean_s": round(statistics.mean(e[3] for e in eps), 2) if eps else "",
            "episodes_per_min": round(len(eps) / minutes, 2) if minutes else "",
            "shared_prop_no_board": prop(sum(1 for s in shared if s and s != "board")),
            "chance_prop_no_board": round(chance_nb, 4) if n else "",
            "shared_minus_chance_no_board": round(n_shared_nb / n - chance_nb, 4) if n else "",
            "host_on_partner": prop(lh.count("partner")),
            "client_on_partner": prop(lc.count("partner")),
            "shared_s_by_object": "|".join(f"{o}={k * SAMPLE_DT:.1f}" for o, k in sorted(per_obj.items())),
            "host_file": os.path.basename(host_path), "client_file": os.path.basename(client_path),
        })
    return rows


# ---- folder mode ----

def _meta_synthetic(path):
    meta = path[:-4] + "_meta.json"
    if not os.path.exists(meta):
        return False
    with open(meta, encoding="utf-8") as fh:
        return bool(json.load(fh).get("synthetic"))


def _session_start_detail(path):
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["event"] == "session_start":
                return r["detail"]
    return ""


def find_team_runs(root, synthetic=False):
    """[(host path, client path)]: team runs with the same pair/case/day started < 3 min apart, newest copy of a file
    wins. The client is the headset that placed the scene from the shared anchor (placement=shared_anchor);
    if neither did, the one whose clock runs behind on the shared events."""
    newest = {}
    for folder, _, files in os.walk(root):
        for f in files:
            if f.endswith(".csv") and RUN_NAME.fullmatch(f[:-4]):
                p = os.path.join(folder, f)
                if f not in newest or os.path.getmtime(p) > os.path.getmtime(newest[f]):
                    newest[f] = p
    runs = []
    for f, p in newest.items():
        pair, pid, cond, case, stamp = RUN_NAME.match(f[:-4]).groups()
        detail = _session_start_detail(p)
        if cond == "B" and "team=1" in detail and (synthetic or not _meta_synthetic(p)):
            secs = int(stamp[9:11]) * 3600 + int(stamp[11:13]) * 60 + int(stamp[13:15])
            runs.append(((pair, case, stamp[:8]), secs, pid, p, "placement=shared_anchor" in detail))
    runs.sort()
    out, used = [], set()
    for i, a in enumerate(runs):
        for b in runs[i + 1:]:
            if a[3] in used or b[3] in used or a[0] != b[0] or a[2] == b[2] or abs(a[1] - b[1]) >= 180:
                continue
            if a[4] != b[4]:
                host, client = (b, a) if a[4] else (a, b)
            else:
                off, _, _ = clock_offset(Run(a[3]), Run(b[3]))
                host, client = (a, b) if off >= 0 else (b, a)
            out.append((host[3], client[3]))
            used.update((a[3], b[3]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("files", nargs="*", help="HOST.csv CLIENT.csv")
    ap.add_argument("--folder", help="find every team run under this folder")
    ap.add_argument("--out", help="output CSV (default: shared_attention.csv in the folder, or next to HOST.csv)")
    ap.add_argument("--thresholds", default=",".join(f"{t:g}" for t in DEFAULT_THRESHOLDS))
    ap.add_argument("--synthetic", action="store_true", help="include runs marked synthetic in --folder mode")
    a = ap.parse_args(argv)
    thresholds = [float(x) for x in a.thresholds.split(",")]
    if a.folder:
        jobs = find_team_runs(a.folder, a.synthetic)
        out = a.out or os.path.join(a.folder, "shared_attention.csv")
    elif len(a.files) == 2:
        jobs = [tuple(a.files)]
        out = a.out or os.path.join(os.path.dirname(a.files[0]), "shared_attention.csv")
    else:
        ap.error("give HOST.csv CLIENT.csv, or --folder")
    rows = [r for h, c in jobs for r in analyse(h, c, thresholds)]
    if not rows:
        print("No team runs found.")
        return 1
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{'pair':5} {'case':4} {'host':4} {'cli':4} {'deg':>3} {'pairs':>5} {'offset':>7} {'spread':>6} {'dist_m':>6} "
          f"{'shared':>6} {'chance':>6} {'s-c':>6} {'h_on':>5} {'c_on':>5} {'eps':>3} {'mean_s':>6} {'/min':>5} {'s-c_nb':>6}")
    for r in rows:
        print(f"{r['pair']:5} {r['case']:4} {r['host']:4} {r['client']:4} {r['threshold_deg']:>3g} {r['valid_pairs']:>5} "
              f"{r['clock_offset_s']:>+7.3f} {r['offset_spread_s']!s:>6} {r['partner_distance_horizontal_m']!s:>6} "
              f"{r['shared_prop']!s:>6} {r['chance_prop']!s:>6} {r['shared_minus_chance']!s:>6} {r['host_on_target']!s:>5} {r['client_on_target']!s:>5} "
              f"{r['episodes']:>3} {r['episode_mean_s']!s:>6} {r['episodes_per_min']!s:>5} {r['shared_minus_chance_no_board']!s:>6}")
    print("Wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
