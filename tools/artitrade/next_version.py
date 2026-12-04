#!/usr/bin/env python3
"""Next ARTITRADE version under the owner's rule (USER_STANDING_RULES.md R1).

0.0.20 is the last 0.0.x. Then 0.1.0 ... 0.1.9, 0.2.0 ... : the last number counts
0..9, after 9 the middle number increases by one and the last restarts at 0.
Numeric dot-separated only; nothing else is ever part of a version.

Owner correction 2026-12-04: EVERY number is a single digit. After x.9.9 comes (x+1).0.0, never x.10.0.
0.9.9 was followed by 0.10.0 ... 0.10.4 by mistake; those names are read as 1.0.0 ... 1.0.4 (`normalize`),
so the version after 0.10.3 is 1.0.4 and the one after 0.10.4 / 1.0.4 is 1.0.5.
"""
import re
import sys

PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def parse(version):
    m = PATTERN.match(version)
    if not m:
        raise ValueError("version must be digits separated by dots, e.g. 0.1.0: %r" % version)
    return tuple(int(x) for x in m.groups())


def normalize(major, minor, patch):
    """Fold a two-digit middle number (the 0.10.x mistake) into the major number: 0.10.3 -> 1.0.3."""
    if minor >= 10:
        major, minor = major + minor // 10, minor % 10
    return major, minor, patch


def next_version(version):
    major, minor, patch = normalize(*parse(version))
    if patch >= 9 and (major, minor) != (0, 0):     # 0.0.20 -> 0.1.0 (the 0.0.x series ran past 9)
        minor, patch = minor + 1, 0
        if minor >= 10:
            major, minor = major + 1, 0
        return "%d.%d.%d" % (major, minor, patch)
    if (major, minor) == (0, 0) and patch >= 20:
        return "0.1.0"
    return "%d.%d.%d" % (major, minor, patch + 1)


if __name__ == "__main__":
    print(next_version(sys.argv[1]))
