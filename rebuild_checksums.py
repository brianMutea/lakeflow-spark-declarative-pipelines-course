"""Rebuild solis_data/reference_checksums.json after a change to the generator.

Run from the repository root: python rebuild_checksums.py
"""

from solis_data.checksums import save_reference_checksums

save_reference_checksums()
