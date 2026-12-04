"""1.2.5 (#250, owner 2026-12-05): operation settings of the virtual-short strategies 기준봉(S) / MA(S): pause (whole strategy or one time frame) and the wallet seed per time frame.

One small JSON file written by the phone screens (atomic rename) and read by the short shadow loop at every cycle (re-read only when its modification time changes):
  coin/short_control_v125.json = {"reference": {"paused": false, "paused_frames": ["5m"], "seed": {"5m": 2000000, "30m": 1000000, "60m": 1000000, "day": 2000000}}, "ma": {...}}
Pause = the same meaning as for the Upbit strategies: NO new signal / pending order for the stopped strategy (or time frame), pending virtual orders of it are cancelled, positions that are already open keep being followed and
closed by their rules. Seed = the wallet money per time frame (all rules of that frame); a changed value moves the wallet's `seed` and its `cash` by the same amount, realised results and open positions stay.
Values outside the allowed range (seed 10,000 - 2,000,000,000 won) or an unreadable file are ignored (the last good values stay). Nothing here touches any other strategy.
"""
from __future__ import annotations

import json
from pathlib import Path

VERSION = "SHORT_CONTROL_V125"
FILE = "short_control_v125.json"
KINDS = ("reference", "ma")
FRAMES = ("5m", "30m", "60m", "day")
SEED_MIN = 10_000
SEED_MAX = 2_000_000_000


def path_for(root):
    return Path(root) / "coin" / FILE


def normalise(raw):
    """A clean {kind: {"paused": bool, "paused_frames": [..], "seed": {frame: int}}} from whatever the file holds."""
    out = {}
    raw = raw if isinstance(raw, dict) else {}
    for kind in KINDS:
        r = raw.get(kind) if isinstance(raw.get(kind), dict) else {}
        frames = [f for f in (r.get("paused_frames") or []) if f in FRAMES] if isinstance(r.get("paused_frames"), list) else []
        seeds = {}
        for f, v in (r.get("seed") or {}).items() if isinstance(r.get("seed"), dict) else []:
            try:
                n = int(v)
            except (TypeError, ValueError):
                continue
            if f in FRAMES and SEED_MIN <= n <= SEED_MAX:
                seeds[f] = n
        out[kind] = {"paused": bool(r.get("paused", False)), "paused_frames": sorted(set(frames)), "seed": seeds}
    return out


class Control:
    """Cached reader. `changed` is True once after the content changed."""

    def __init__(self, root):
        self.path = path_for(root)
        self._mtime = None
        self.values = normalise({})
        self.changed = False

    def refresh(self):
        try:
            m = self.path.stat().st_mtime_ns
        except OSError:
            if self._mtime is not None:                                         # the file vanished: back to the defaults (nothing paused), seeds untouched
                self._mtime, self.values, self.changed = None, normalise({}), True
            return self.values
        if m == self._mtime:
            return self.values
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return self.values                                                  # half-written / unreadable: keep the last good values, look again next cycle
        self._mtime = m
        self.values = normalise(raw)
        self.changed = True
        return self.values

    def paused(self, kind, frame=None):
        v = self.values.get(kind) or {}
        return bool(v.get("paused")) or (frame is not None and frame in (v.get("paused_frames") or []))

    def take_changed(self):
        c, self.changed = self.changed, False
        return c
