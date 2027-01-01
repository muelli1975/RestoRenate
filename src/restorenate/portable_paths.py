"""Locate the shipped code and the portable program's writable folder."""
from pathlib import Path


MODULES = Path(__file__).resolve().parent
CODE = MODULES if MODULES.name == '_internal' else MODULES.parents[1]
ROOT = CODE.parent if MODULES.name == '_internal' else CODE
