"""ARTITRADE PC host: runs the unchanged Python engine (app/src/main/python + hash-locked vendor core) without Android."""
PC_HOST_VERSION = "0.4.4"   # exe artefact version, separate from the phone APK version (plan section 6)
from . import edition
if edition.LIVE: PC_HOST_VERSION = edition.LIVE_VERSION
