"""1.0.4 (#228): `datetime.strptime` for the fixed numeric formats the engine uses, without the slow pure-Python parser.

Evidence (error export 2026-12-04, engine hang dumps `py-thread-dump`, 12-04 10:12): of ~25 busy Python threads, EIGHT were inside
`_strptime._strptime` at the same instant (stock_shadow_1m.process_observed_batch, stock_all_venue_bars_v0440.parse_rows,
ma_v061_stock_runtime._slope_closes, market_trend_runtime_v043._stock_bar_end, d_engine.is_krx_regular_reference, d_live.history_bars,
ma_wait_v0770, stock_ma_trend_coverage_v0260) and 35 threads waited for a lock. `strptime` is a pure-Python regular-expression parser that holds the
GIL and a global cache lock; the bar loops call it once per bar (`'%Y%m%d%H%M%S'` alone is in 109 call sites). All of that CPU competes with the
single Kiwoom receive loop, which then misses its ping (1011 keepalive time-outs) and, behind a backlog, drops 94-98 % of the frames of every session.

`datetime.strptime` calls `_strptime._strptime_datetime(cls, string, format)` through the module attribute on every call, so replacing that one function
speeds up the vendor engine and every overlay without touching a call site. Only plain ASCII-digit strings of the exact length of five formats take the fast
path; ANYTHING else (other formats, other lengths, letters, signs, out-of-range values) goes to the original parser, which raises its own errors unchanged.
The result is the same naive `cls(...)` value the original returns (sub-classes such as test clocks included).
"""
from __future__ import annotations

import _strptime

VERSION = "FAST_STRPTIME_V104"
_STATE = {"installed": False, "fallback": 0}          # only the (rare) fallbacks are counted: no write on the hot path
_original = _strptime._strptime_datetime

# format -> (length, field slices into (Y, m, d, H, M, S), literal separators that must be present: (index, char))
_FORMATS = {
    "%Y%m%d%H%M%S": (14, ((0, 4), (4, 6), (6, 8), (8, 10), (10, 12), (12, 14)), ()),
    "%Y%m%d%H%M": (12, ((0, 4), (4, 6), (6, 8), (8, 10), (10, 12)), ()),
    "%Y%m%d": (8, ((0, 4), (4, 6), (6, 8)), ()),
    "%Y-%m-%dT%H:%M:%S": (19, ((0, 4), (5, 7), (8, 10), (11, 13), (14, 16), (17, 19)), ((4, "-"), (7, "-"), (10, "T"), (13, ":"), (16, ":"))),
    "%Y-%m-%d %H:%M:%S": (19, ((0, 4), (5, 7), (8, 10), (11, 13), (14, 16), (17, 19)), ((4, "-"), (7, "-"), (10, " "), (13, ":"), (16, ":"))),
}


def parse(cls, data_string, format):
    if type(data_string) is str:
        try:
            if format == "%Y%m%d%H%M%S":                      # the engine's own key format: 109 call sites, kept as short as possible
                if len(data_string) == 14 and data_string.isdigit() and data_string.isascii():
                    year = int(data_string[:4])
                    if year:
                        return cls(year, int(data_string[4:6]), int(data_string[6:8]), int(data_string[8:10]), int(data_string[10:12]), int(data_string[12:]), 0)
            elif format == "%Y%m%d":
                if len(data_string) == 8 and data_string.isdigit() and data_string.isascii():
                    year = int(data_string[:4])
                    if year:
                        return cls(year, int(data_string[4:6]), int(data_string[6:]), 0, 0, 0, 0)
            else:
                spec = _FORMATS.get(format)
                if spec is not None and len(data_string) == spec[0]:
                    for index, char in spec[2]:
                        if data_string[index] != char:
                            raise ValueError
                    parts = []
                    for a, b in spec[1]:
                        piece = data_string[a:b]
                        if not (piece.isascii() and piece.isdigit()):
                            raise ValueError
                        parts.append(int(piece))
                    if parts[0] >= 1:                           # year 0000: the original parser fails in its own way
                        return cls(*(parts + [0] * (6 - len(parts)) + [0]))
        except (ValueError, OverflowError, TypeError):
            pass                                                # out of range etc.: the original raises its own error
    _STATE["fallback"] += 1
    return _original(cls, data_string, format)


def install():
    if _STATE["installed"]:
        return False
    _strptime._strptime_datetime = parse
    _STATE["installed"] = True
    return True


def uninstall():
    _strptime._strptime_datetime = _original
    _STATE["installed"] = False
