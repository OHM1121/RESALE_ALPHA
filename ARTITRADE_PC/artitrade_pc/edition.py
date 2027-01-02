"""Two programs from one source (owner 2027-01-02): the running one stays paper; 실전 is the SAME program - same screens, same engine - whose fills go to the real accounts.
The 실전 exe carries the file `edition_live`; a source run uses ARTITRADE_EDITION=LIVE. Everything it owns lives in another data folder."""
import os, pathlib, sys

LIVE = os.environ.get("ARTITRADE_EDITION") == "LIVE" or (pathlib.Path(getattr(sys, "_MEIPASS", "") or "/nowhere") / "edition_live").is_file()
LIVE_VERSION = "0.0.3"
LIVE_STOCK = os.environ.get("ARTITRADE_LIVE_STOCK") == "1"      # owner 2027-01-02: 실전 trades coins only for now; its stock half (Kiwoom connection and orders) is built in but off, stocks go on in the paper program
NAME = "ARTITRADE 실전" if LIVE else "ARTITRADE"
FOLDER = "ARTITRADE_LIVE" if LIVE else "ARTITRADE"
