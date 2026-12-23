import hashlib
import json
import os
import tempfile

from . import config as C
from .files import all_windows
from .landing import write_landing_files

REFERENCE_FILE = os.path.join(os.path.dirname(__file__), "reference_checksums.json")


def file_checksum(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def folder_checksums(folder):
    """Checksum every file in the prepared windows, keyed by its path inside folder"""
    checksums = {}
    for window in all_windows():
        for root, _, files in os.walk(os.path.join(folder, window)):
            for name in files:
                path = os.path.join(root, name)
                checksums[os.path.relpath(path, folder).replace(os.sep, "/")] = file_checksum(path)
    return checksums


def compare_with_reference(folder):
    """List every prepared file that is missing, extra or different from the reference"""
    with open(REFERENCE_FILE) as f:
        reference = json.load(f)["files"]
    actual = folder_checksums(folder)

    problems = []
    for path in sorted(reference.keys() - actual.keys()):
        problems.append(f"missing: {path}")
    for path in sorted(actual.keys() - reference.keys()):
        problems.append(f"not expected: {path}")
    for path in sorted(reference.keys() & actual.keys()):
        if reference[path] != actual[path]:
            problems.append(f"different contents: {path}")
    return len(reference), problems


def save_reference_checksums():
    """Rebuild the reference after a change to the generator"""
    with tempfile.TemporaryDirectory() as folder:
        write_landing_files(folder)
        checksums = folder_checksums(folder)

    with open(REFERENCE_FILE, "w", newline="\n") as f:
        json.dump({"dataset_version": C.DATASET_VERSION, "files": checksums}, f, indent=2, sort_keys=True)

    print(f"Saved {len(checksums)} checksums to {REFERENCE_FILE}")
