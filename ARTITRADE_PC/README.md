# ARTITRADE PC host (M1)
Runs the unchanged PAPER engine (`ARTITRADE_ANDROID/app/src/main/python` + hash-locked vendor core) headless on PC. Plan: `docs/artitrade/APK_TO_EXE_PLAN_20261213.md`.
`python -m artitrade_pc.host [--seconds N]` — data folder `%APPDATA%\ARTITRADE` (override `ARTITRADE_PC_HOME`). Live orders always off.
Tests: `cd ARTITRADE_PC && python -m unittest discover -s tests` (Python 3.11 = same as the phone).
