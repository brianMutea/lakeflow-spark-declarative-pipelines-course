"""Course helpers that prepare the workspace and deliver Solis's files.

These run in a Databricks notebook on serverless compute. For local testing,
set the environment variable SOLIS_VOLUME_ROOT to a folder that stands in
for /Volumes/<catalog>; the Spark steps are then skipped.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime, timezone

from . import config as C
from .generator import write_releases

_state = {"catalog": C.DEFAULT_CATALOG}


# ---------------------------------------------------------------------------
# Paths and Spark
# ---------------------------------------------------------------------------

def _local_root():
    return os.environ.get("SOLIS_VOLUME_ROOT")


def _root():
    return _local_root() or f"/Volumes/{_state['catalog']}"


def _prepared():
    return os.path.join(_root(), "landing", "prepared")


def _source_files():
    return os.path.join(_root(), "landing", "source_files")


def _course_dir():
    return os.path.join(_prepared(), "_course")


def _log_path():
    return os.path.join(_course_dir(), "release_log.json")


def _spark():
    if _local_root():
        return None
    from pyspark.sql import SparkSession
    return SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def _write_json(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = os.path.join(os.path.dirname(path), "." + os.path.basename(path) + ".tmp")
    with open(temp, "w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2)
    os.replace(temp, path)


def _copy_into_place(source, target):
    """Copy a file so the pipeline never sees it half-written.

    The copy goes to a hidden temporary name first, which Spark's file sources skip,
    and is then renamed to its final name.
    """
    os.makedirs(os.path.dirname(target), exist_ok=True)
    temp = os.path.join(os.path.dirname(target), "." + os.path.basename(target) + ".tmp")
    shutil.copyfile(source, temp)
    os.replace(temp, target)


def _manifest(release_id):
    return _read_json(os.path.join(_prepared(), release_id, "manifest.json"))


def _prepared_releases():
    return [r for r in C.RELEASE_ORDER if _manifest(r) is not None]


def _log():
    return _read_json(_log_path(), default=[])


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

def _create_objects(catalog):
    spark = _spark()
    if spark is None:
        for schema, volume in C.VOLUMES:
            os.makedirs(os.path.join(_root(), schema, volume), exist_ok=True)
        print("  local test: created volume folders, skipped catalog and schemas")
        return
    try:
        spark.sql(f"CREATE CATALOG IF NOT EXISTS {catalog}")
    except Exception as error:  # noqa: BLE001
        raise RuntimeError(
            f"Could not create the catalog {catalog}. If your workspace doesn't allow new catalogs, "
            f"run setup_course(catalog='workspace') to use the workspace catalog instead.\n{error}") from error
    for schema in C.SCHEMAS:
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")
    for schema, volume in C.VOLUMES:
        spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalog}.{schema}.{volume}")
    print(f"  created catalog {catalog}, {len(C.SCHEMAS)} schemas and {len(C.VOLUMES)} volumes")


def _check_files():
    """Compare every prepared file with its manifest and the reference checksums."""
    reference = _reference_checksums()
    problems, checked = [], 0
    for release_id in _prepared_releases():
        for f in _manifest(release_id)["files"]:
            path = os.path.join(_prepared(), release_id, f["path"])
            checked += 1
            if not os.path.exists(path):
                problems.append(f"missing: {release_id}/{f['path']}")
                continue
            actual = _sha256(path)
            if actual != f["sha256"]:
                problems.append(f"changed: {release_id}/{f['path']}")
            ref = reference.get(f"{release_id}/{f['path']}") if reference else None
            if reference and ref != actual:
                problems.append(f"differs from the reference checksum: {release_id}/{f['path']}")
    return checked, problems, reference is not None


def _reference_checksums():
    path = os.path.join(os.path.dirname(__file__), "reference_checksums.json")
    data = _read_json(path)
    if not data or data.get("dataset_version") != C.DATASET_VERSION:
        return None
    return data["files"]


def setup_course(catalog: str = C.DEFAULT_CATALOG, force: bool = False):
    """Create the catalog, schemas and volumes, generate Solis's data, and check every file."""
    _state["catalog"] = catalog
    print(f"Solis course setup, dataset version {C.DATASET_VERSION}")

    print("1. Creating the catalog, schemas and volumes")
    _create_objects(catalog)

    print("2. Generating Solis's data into landing.prepared")
    info = _read_json(os.path.join(_course_dir(), "dataset.json"))
    if info and info.get("dataset_version") == C.DATASET_VERSION and not force:
        print("  already prepared, skipping generation (use force=True to rebuild)")
    else:
        if force:
            for release_id in C.RELEASE_ORDER:
                shutil.rmtree(os.path.join(_prepared(), release_id), ignore_errors=True)
        write_releases(_prepared())

    print("3. Checking every prepared file against its checksum")
    checked, problems, has_reference = _check_files()
    if problems:
        print(f"  FAILED: {len(problems)} of {checked} files")
        for problem in problems[:20]:
            print(f"    {problem}")
        print("  Run setup_course(force=True) to rebuild the files.")
    else:
        source = "the reference checksums" if has_reference else "their manifests"
        print(f"  all {checked} files match {source}")
    print("Setup finished." if not problems else "Setup finished with problems.")


# ---------------------------------------------------------------------------
# Deliveries
# ---------------------------------------------------------------------------

def release(release_id: str):
    """Deliver one prepared release into landing.source_files, in course order."""
    manifest = _manifest(release_id)
    if manifest is None:
        if release_id in C.RELEASE_ORDER:
            raise ValueError(f"{release_id} isn't prepared in dataset version {C.DATASET_VERSION}.")
        raise ValueError(f"{release_id} isn't a course delivery.")
    log = _log()
    released_ids = [entry["release_id"] for entry in log]
    if release_id in released_ids:
        print(f"{release_id} was already released. Nothing to do.")
        return
    expected = C.RELEASE_ORDER[len(released_ids)]
    if release_id != expected:
        raise ValueError(f"Deliveries go out in order. The next one is {expected}.")

    for f in manifest["files"]:
        _copy_into_place(os.path.join(_prepared(), release_id, f["path"]),
                         os.path.join(_source_files(), f["path"]))
    log.append({"release_id": release_id, "released_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    _write_json(_log_path(), log)
    count = len(manifest["files"])
    print(f"Released {release_id}: {count} {'file' if count == 1 else 'files'} delivered to landing.source_files.")


def released():
    """List the deliveries released so far."""
    log = _log()
    if not log:
        print("No deliveries released yet.")
        return
    print("Released deliveries:")
    for entry in log:
        print(f"  {entry['release_id']}  released {entry['released_at']}")


def show_release(release_id: str):
    """List the files a delivery brings and where they land. Shows no expected results."""
    manifest = _manifest(release_id)
    if manifest is None:
        raise ValueError(f"{release_id} isn't prepared in dataset version {C.DATASET_VERSION}.")
    is_released = release_id in [entry["release_id"] for entry in _log()]
    status = "released" if is_released else "not released yet"
    print(f"{release_id} ({status}), business dates {', '.join(manifest['business_dates'])}")
    for f in manifest["files"]:
        location = f"landing/source_files/{f['path']}"
        print(f"  {f['system']:<4} {f['entity']:<18} {location}  ({f['bytes']:,} bytes)")


# ---------------------------------------------------------------------------
# Verification and resets
# ---------------------------------------------------------------------------

def _verify_results():
    """Run the workspace checks and return (name, passed, hint) rows. passed is None when skipped."""
    results = []

    def record(name, ok, hint=""):
        results.append((name, ok, hint))

    spark = _spark()
    if spark is None:
        record("Catalog and schemas", None, "skipped in local test")
    else:
        try:
            names = {row[0] for row in spark.sql(f"SHOW SCHEMAS IN {_state['catalog']}").collect()}
            missing = [s for s in C.SCHEMAS if s not in names]
            record("Catalog and schemas", not missing, f"missing schemas: {', '.join(missing)}. Run setup_course().")
        except Exception:  # noqa: BLE001
            record("Catalog and schemas", False, f"catalog {_state['catalog']} not found. Run setup_course().")

    missing_volumes = [f"{s}.{v}" for s, v in C.VOLUMES if not os.path.isdir(os.path.join(_root(), s, v))]
    record("Storage volumes", not missing_volumes, f"missing volumes: {', '.join(missing_volumes)}. Run setup_course().")

    info = _read_json(os.path.join(_course_dir(), "dataset.json"))
    record("Dataset version", bool(info) and info.get("dataset_version") == C.DATASET_VERSION,
           "the prepared data is from another version. Run setup_course(force=True).")

    checked, problems, _ = _check_files()
    record("File integrity", checked > 0 and not problems,
           (problems[0] if problems else "no prepared files") + ". Run setup_course(force=True).")

    log_ids = [entry["release_id"] for entry in _log()]
    record("Release history", log_ids == C.RELEASE_ORDER[: len(log_ids)],
           "deliveries are out of order. Run reset_lab('setup'), then release them in order.")

    expected_files = set()
    for release_id in log_ids:
        manifest = _manifest(release_id)
        if manifest:
            expected_files.update(f["path"] for f in manifest["files"])
    actual_files = set()
    for folder, _, files in os.walk(_source_files()):
        for name in files:
            actual_files.add(os.path.relpath(os.path.join(folder, name), _source_files()).replace(os.sep, "/"))
    record("Delivered files", expected_files == actual_files,
           "landing.source_files holds files that weren't released, or is missing some. Run reset_lab('setup').")

    record("Product reference", "d000" in log_ids and any(p.startswith("pim/product_reference/") for p in actual_files),
           "release d000 first.")
    return results


def verify_setup():
    """Check that the course catalog, schemas, volumes and files are ready."""
    results = _verify_results()
    print("Solis workspace check")
    for name, ok, hint in results:
        status = "SKIP" if ok is None else ("PASS" if ok else "FAIL")
        line = f"  {name:<22}{status}"
        if ok is False:
            line += f"  {hint}"
        print(line)
    passed = all(ok is not False for _, ok, _ in results)
    print("Ready." if passed else "Fix the failed checks, then run verify_setup() again.")


def reset_lab(name: str):
    """Restore a documented starting point. Version 0.1.0 supports 'setup' only."""
    if name != "setup":
        raise NotImplementedError(f"The reset for {name} arrives with that chapter's course code.")
    # Empty the volume without removing the volume's own root folder.
    os.makedirs(_source_files(), exist_ok=True)
    for entry in os.listdir(_source_files()):
        path = os.path.join(_source_files(), entry)
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
    _write_json(_log_path(), [])
    print("Cleared landing.source_files and the release history. Release d000 to start again.")
