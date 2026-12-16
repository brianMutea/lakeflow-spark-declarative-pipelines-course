"""Write solis_data/reference_checksums.json from a fresh build.

Run from the repository root after any change to the generator:

    python tools/make_reference_checksums.py
"""

import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from solis_data import config as C  # noqa: E402
from solis_data.generator import write_releases  # noqa: E402

with tempfile.TemporaryDirectory() as out:
    info, manifests = write_releases(out, log=lambda _: None)

files = {f"{m['release_id']}/{f['path']}": f["sha256"] for m in manifests for f in m["files"]}
reference = {"dataset_version": C.DATASET_VERSION, "dataset_checksum": info["dataset_checksum"], "files": files}
target = os.path.join(ROOT, "solis_data", "reference_checksums.json")
with open(target, "w", encoding="utf-8") as handle:
    json.dump(reference, handle, indent=1, sort_keys=True)
print(f"Wrote {len(files)} checksums to {target}")
