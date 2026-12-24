#!/usr/bin/env python3
"""Sync the published directory to object storage, 1:1.

``catalog/`` *is* the published catalog: everything under it is published, and
nothing outside it ever is. That boundary is the whole publish contract, and it
is enforced structurally — this script walks ``publish_dir`` and has no flag,
argument, or config key that widens the walk. Config lives in
``catalog.publish.yaml``.

    python3 tools/publish.py            # dry run: what would change
    python3 tools/publish.py --confirm  # upload; needs AWS credentials
    python3 tools/publish.py --confirm --force   # re-upload everything

Change detection compares local size and MD5 against the object's size and
ETag, so a normal publish uploads only what changed. Three caveats, all
inherited from what a bucket listing can tell you:

- A listing carries no Content-Type, so a file whose bytes are unchanged but
  whose content-type mapping changed is skipped. Run ``--force`` after editing
  CONTENT_TYPES.
- Multipart-uploaded objects have a compound ETag that is not an MD5. Those are
  compared on size alone.
- ``--force`` skips the listing entirely.

**It never deletes.** Removing a file from the published directory does not
unpublish it. Delete the object yourself if that is what you meant.

If boto3 is missing or the listing fails, every file is treated as changed and
a dry run still works offline. It never silently skips.

Both AWS calls go through one session, built by ``aws_session`` from the
optional ``profile`` and ``region`` keys. Source Cooperative wants a named
profile, and the default session can select the wrong account without one.

Uploads run on a bounded thread pool of MAX_UPLOAD_WORKERS threads. A failed
object is named on stderr and the run exits non-zero. One failure does not
stop the other uploads.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "catalog.publish.yaml"

# Values the template ships with. Publishing while any of these survives would
# upload to a bucket that is not yours, so it is refused before any AWS call.
SENTINELS = ("EXAMPLE-BUCKET", "EXAMPLE-PREFIX", "example.invalid")

CONTENT_TYPES = {
    ".json": "application/json",
    ".geojson": "application/geo+json",
    ".parquet": "application/vnd.apache.parquet",
    ".pmtiles": "application/vnd.pmtiles",
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".tif": "image/tiff; application=geotiff",
    ".tiff": "image/tiff; application=geotiff",
    ".laz": "application/vnd.laszip",
    ".xml": "application/xml",
    ".yaml": "application/yaml",
}
DEFAULT_TYPE = "application/octet-stream"

# MapLibre style documents are .json but carry a more specific type, which is
# what lets a browser dispatch on them.
STYLE_TYPE = "application/vnd.mapbox.style+json"

# A catalog is thousands of small JSON objects, and one round trip to
# us-west-2 costs about 238 ms. A serial loop leaves the link idle for that
# whole time. Measured on a real catalog: 4,035 objects took 23 minutes in
# serial, and 16 workers moved the remaining 1,786 objects in 46 seconds.
MAX_UPLOAD_WORKERS = 16

# Progress is printed every this many objects, not once per object, so a
# publish of thousands of files stays readable.
PROGRESS_EVERY = 100


@dataclass(frozen=True)
class Upload:
    """One local file and the object key it publishes to."""

    local: Path
    key: str
    content_type: str


def load_config(path: Path = CONFIG) -> dict[str, str]:
    """Read the flat scalar map in catalog.publish.yaml.

    Deliberately not a YAML parser. The file is a flat map of strings by
    design, so the template publishes with no dependencies at all. Do not add
    nesting to it.

    ``write_prefix``, ``public_base`` and ``publish_dir`` are required.
    ``region``, ``profile`` and ``endpoint_url`` are optional scalars and may
    be absent or empty. ``endpoint_url`` targets an S3-compatible host such
    as Source Cooperative, which does not serve from AWS S3.
    """
    config: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        config[key.strip()] = value.strip().strip("'\"")
    # CI writes the real bucket through the org OIDC role, not the local
    # Source Cooperative proxy profile. The workflow says so with these.
    import os
    for key in ("write_prefix", "endpoint_url", "profile"):
        env = os.environ.get(f"PUBLISH_{key.upper()}")
        if env is not None:
            config[key] = env
    missing = {"write_prefix", "public_base", "publish_dir"} - config.keys()
    if missing:
        sys.exit(f"{path.name} is missing: {', '.join(sorted(missing))}")
    return config


def split_s3_uri(uri: str) -> tuple[str, str]:
    """Split s3://bucket/some/prefix into ("bucket", "some/prefix")."""
    if not uri.startswith("s3://"):
        sys.exit(f"write_prefix must start with s3:// — got {uri!r}")
    rest = uri[len("s3://"):].strip("/")
    bucket, _, prefix = rest.partition("/")
    if not bucket:
        sys.exit(f"write_prefix names no bucket — got {uri!r}")
    return bucket, prefix


def unedited_sentinels(config: dict[str, str]) -> list[str]:
    """Sentinel values still present in the config, if any."""
    blob = f"{config['write_prefix']} {config['public_base']}"
    return [s for s in SENTINELS if s in blob]


def content_type_for(path: Path) -> str:
    """The Content-Type an object gets, by suffix and by location."""
    if path.suffix == ".json" and (
        path.name.endswith(".style.json") or "styles" in path.parts
    ):
        return STYLE_TYPE
    return CONTENT_TYPES.get(path.suffix.lower(), DEFAULT_TYPE)


def is_publishable(rel: Path) -> bool:
    """False for paths the publisher skips inside the published directory.

    Dotfiles and dot-directories are skipped, which covers .gitkeep and any
    .portolan tooling state. A template cannot know whether a downstream user's
    .portolan/metadata.yaml holds something they want public, so it publishes
    none of it.
    """
    return not any(part.startswith(".") for part in rel.parts)


def collect_uploads(config: dict[str, str], root: Path = ROOT) -> list[Upload]:
    """Every file that would be uploaded, in sorted order.

    The walk is rooted at publish_dir and nothing else. This is the function
    that makes "nothing outside the published directory is published" true.
    """
    _, prefix = split_s3_uri(config["write_prefix"])
    base = root / config["publish_dir"]
    if not base.is_dir():
        sys.exit(f"publish_dir does not exist: {base}")
    uploads = []
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(base)
        if not is_publishable(rel):
            continue
        key = f"{prefix}/{rel.as_posix()}" if prefix else rel.as_posix()
        uploads.append(Upload(path, key, content_type_for(path)))
    return uploads


def public_exists(config: dict[str, str], key: str) -> bool | None:
    """Whether the public copy of a published path exists: True, False on a 404 (or 403,
    which the bucket returns for a missing key), None when the question went unanswered."""
    import urllib.error
    import urllib.request
    url = f"{config['public_base'].rstrip('/')}/{key}"
    try:
        urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30).close()
        return True
    except urllib.error.HTTPError as exc:
        return False if exc.code in (403, 404) else None
    except (urllib.error.URLError, TimeoutError, OSError):
        return None


def missing_children(base: Path) -> list[str]:
    """Item and child links of the catalog and collection documents whose targets are not in
    the published directory, as (document, target path relative to the directory)."""
    import json
    out = []
    for doc in sorted(base.rglob("*.json")):
        if doc.name not in ("catalog.json", "collection.json"):
            continue
        try:
            links = json.loads(doc.read_text()).get("links", [])
        except ValueError:
            continue
        for link in links:
            href = link.get("href", "")
            if link.get("rel") in ("item", "child") and "://" not in href:
                target = (doc.parent / href).resolve()
                if not target.is_file():
                    out.append((doc.relative_to(base).as_posix(), target.relative_to(base.resolve()).as_posix()))
    return out


def md5(path: Path) -> str:
    digest = hashlib.md5()  # noqa: S324 - matches S3 ETag, not a security use
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_unchanged(upload: Upload, index: dict[str, tuple[int, str]]) -> bool:
    """True when the object already matches the local bytes.

    A compound (multipart) ETag is not an MD5, so those compare on size alone.
    """
    entry = index.get(upload.key)
    if entry is None:
        return False
    size, etag = entry
    if size != upload.local.stat().st_size:
        return False
    etag = etag.strip('"')
    if "-" in etag:
        return True
    return etag == md5(upload.local)


def aws_session(config: dict[str, str]):
    """The one boto3 session every AWS call in this script is built from.

    ``profile`` and ``region`` are optional. An absent or empty value means
    "let boto3 decide", which is the behavior this script had before profiles
    existed. Raises ImportError when boto3 is missing, and ProfileNotFound
    when the named profile is not in the AWS config.
    """
    import boto3

    # In CI there is no named profile: credentials arrive as environment
    # variables, and the workflow clears the profile with PUBLISH_PROFILE="".
    # Exported keys alone do not drop it, so a local run keeps its endpoint.
    profile = config.get("profile") or None
    return boto3.Session(
        profile_name=profile,
        region_name=config.get("region") or None,
    )


# Source Cooperative sits behind a CDN that answers 524 when its origin takes
# too long on an UploadPart. botocore's standard retry mode covers 500, 502,
# 503 and 504 but not 524, so a part that times out fails the whole file. Both
# 2022 and 2023 died this way after their data had already been rebuilt.
RETRY_STATUS = {500, 502, 503, 504, 520, 522, 524}
# A dropped connection carries no HTTP status at all, so a status-only rule
# never retries it. A 1.3 GB archive is twenty-odd parts, and losing any one of
# them failed the whole file: "Could not connect to the endpoint URL ...
# partNumber=7". Matched by class name to avoid importing botocore here, which
# the dry-run and test paths deliberately run without.
RETRY_EXCEPTIONS = {
    "EndpointConnectionError", "ConnectionClosedError", "ConnectTimeoutError",
    "ReadTimeoutError", "ConnectionError", "IncompleteReadError",
    "ResponseStreamingError", "RemoteDisconnected", "ProtocolError",
}
UPLOAD_ATTEMPTS = 6


def client_config():
    """botocore retry and timeout settings, or None when botocore is absent.

    Returning None rather than raising keeps the dry-run and test paths, which
    never touch AWS, working without boto3 installed.
    """
    try:
        from botocore.config import Config
    except ImportError:
        return None
    return Config(retries={"max_attempts": 10, "mode": "standard"},
                  read_timeout=180, connect_timeout=30)


def transfer_config():
    """Multipart settings, or None when boto3 is absent.

    Larger parts mean fewer requests and so fewer chances to hit a timeout: a
    460 MB file is 58 parts at the 8 MB default and 8 parts at 64 MB.
    """
    try:
        from boto3.s3.transfer import TransferConfig
    except ImportError:
        return None
    return TransferConfig(multipart_threshold=64 * 1024 * 1024,
                          multipart_chunksize=64 * 1024 * 1024,
                          max_concurrency=4, use_threads=True)


def s3_client(session, config: dict[str, str]):
    """An S3 client honoring ``endpoint_url`` when the config sets one.

    Source Cooperative serves S3 at its own host, so a client built without
    the endpoint silently talks to AWS instead.
    """
    kwargs = {}
    endpoint = config.get("endpoint_url") or None
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    cfg = client_config()
    if cfg is not None:
        kwargs["config"] = cfg
    return session.client("s3", **kwargs)


def status_of(exc) -> int | None:
    meta = getattr(exc, "response", None) or {}
    return (meta.get("ResponseMetadata") or {}).get("HTTPStatusCode")


def is_transient(exc) -> bool:
    """Worth another attempt: a gateway status, or a lost connection."""
    if status_of(exc) in RETRY_STATUS:
        return True
    names = {t.__name__ for t in type(exc).__mro__}
    if "SSLError" in names:  # a certificate that fails now fails on every retry
        return False
    # boto3's S3Transfer wraps a ClientError in S3UploadFailedError, which carries the
    # status only in its message ("... (524) when calling the UploadPart operation").
    # The ClientError it wraps stays on __context__, with the real HTTP status.
    if "S3UploadFailedError" in names:
        inner = exc.__context__ or exc.__cause__
        if inner is not None and status_of(inner) in RETRY_STATUS:
            return True
        return any(f"({code})" in str(exc) for code in RETRY_STATUS)
    return bool(names & RETRY_EXCEPTIONS)


def remote_index(
    bucket: str, prefix: str, config: dict[str, str], strict: bool = False
) -> dict[str, tuple[int, str]] | None:
    """Size and ETag for every object under the prefix, or {} when unreadable (None with
    strict, so an empty bucket and an unreadable one can be told apart)."""
    try:
        client = s3_client(aws_session(config), config)
        index = {}
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                index[obj["Key"]] = (obj["Size"], obj["ETag"])
        return index
    except ImportError:
        print("note: boto3 is not installed; treating every file as changed")
        return None if strict else {}
    except Exception as exc:  # noqa: BLE001 - any failure means "unknown"
        print(f"note: could not list s3://{bucket}/{prefix} ({exc});")
        print("      treating every file as changed")
        return None if strict else {}


def is_item_json(key: str) -> bool:
    """An item document: <collection>/<scene>/<scene>.json."""
    parts = key.split("/")
    return len(parts) >= 3 and parts[-1] == f"{parts[-2]}.json"


def publish_wave(key: str) -> int:
    """0 for data files, 1 for item JSON, 2 for collection.json and the Markdown documents,
    3 for catalog.json, which links the collections."""
    name = key.rsplit("/", 1)[-1]
    if is_item_json(key):
        return 1
    if name == "catalog.json":
        return 3
    if name == "collection.json" or name.endswith(".md"):
        return 2
    return 0


def upload_all(session, bucket: str, uploads: list[Upload], config: dict[str, str] | None = None) -> list[str]:
    """Upload every object on a bounded pool. Returns the keys that failed.

    Every upload is attempted. One failure does not cancel the rest, so the
    caller reports all of them at once.

    A botocore client is safe to *call* from many threads, but the Session is
    not safe to create clients from concurrently. So each worker thread builds
    its own client once, and a lock covers only that creation.
    """
    thread_state = threading.local()
    new_client = threading.Lock()

    def client() -> object:
        existing = getattr(thread_state, "client", None)
        if existing is not None:
            return existing
        with new_client:
            thread_state.client = s3_client(session, config or {})
        return thread_state.client

    xfer = transfer_config()

    def put(upload: Upload) -> None:
        # Retry the whole file on a gateway-class failure. Uploading a part
        # twice is safe: multipart parts are addressed by number, so a repeat
        # replaces rather than appends.
        import time

        extra = {"ExtraArgs": {"ContentType": upload.content_type}}
        if xfer is not None:
            extra["Config"] = xfer
        for attempt in range(1, UPLOAD_ATTEMPTS + 1):
            try:
                client().upload_file(
                    str(upload.local), bucket, upload.key, **extra)
                return
            except Exception as exc:  # noqa: BLE001 - retry decision below
                if not is_transient(exc) or attempt == UPLOAD_ATTEMPTS:
                    raise
                wait = min(60, 2 ** attempt)
                why = status_of(exc) or type(exc).__name__
                print(f"  retry {upload.key} after {why} "
                      f"({attempt}/{UPLOAD_ATTEMPTS - 1}, {wait}s)")
                time.sleep(wait)

    failures: list[str] = []
    done = 0
    total = len(uploads)
    with ThreadPoolExecutor(max_workers=MAX_UPLOAD_WORKERS) as pool:
        futures = {pool.submit(put, u): u for u in uploads}
        for future in as_completed(futures):
            upload = futures[future]
            done += 1
            try:
                future.result()
            except Exception as exc:  # noqa: BLE001 - report, do not abort
                failures.append(upload.key)
                print(f"  FAILED  {upload.key}: {exc}", file=sys.stderr,
                      flush=True)
            if done % PROGRESS_EVERY == 0 or done == total:
                print(f"  {done}/{total} done", flush=True)
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sync the published directory to object storage, 1:1.",
        epilog="Dry run by default. Never deletes.",
    )
    parser.add_argument(
        "--confirm", action="store_true", help="actually upload"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-upload everything; skip the remote listing",
    )
    args = parser.parse_args()

    config = load_config()

    stale = unedited_sentinels(config)
    if stale:
        print("catalog.publish.yaml still carries template values:")
        for value in stale:
            print(f"  {value}")
        print("\nEdit write_prefix and public_base in catalog.publish.yaml.")
        return 1

    bucket, prefix = split_s3_uri(config["write_prefix"])
    uploads = collect_uploads(config)
    if not uploads:
        print(f"nothing under {config['publish_dir']}/ to publish",
              file=sys.stderr)
        return 1

    listing = None if args.force else remote_index(bucket, prefix, config, strict=True)
    index = listing or {}
    # A link to a file neither here nor already in the bucket would be published broken.
    # (A fresh checkout has no item JSON; a metadata-only publish is fine while the bucket
    # holds the items.)
    # The bucket listing decides; only without one (--force, or no listing permission) is the
    # public URL asked, and an unanswered request is "unknown", never "missing".
    absent, unknown = [], []
    for src, key in missing_children(ROOT / config["publish_dir"]):
        if listing is not None:
            if (f"{prefix}/{key}" if prefix else key) not in listing:
                absent.append((src, key))
            continue
        # public_base serves the configured destination only, not one the environment chose.
        moved = any(k in os.environ for k in ("PUBLISH_WRITE_PREFIX", "PUBLISH_ENDPOINT_URL", "PUBLISH_PROFILE"))
        found = None if moved else public_exists(config, key)
        (unknown if found is None else absent if not found else []).append((src, key))
    for what, rows in (("neither this checkout nor the bucket has", absent),
                       ("this checkout lacks and that could not be checked in the bucket", unknown)):
        if rows:
            msg = (f"{len(rows)} catalog links point at files {what}, e.g. {rows[0][0]} -> {rows[0][1]}: "
                   "build the items first (tools/build_catalog.py)")
            if args.confirm:
                sys.exit(msg)
            print(f"warning: {msg}; --confirm will refuse", file=sys.stderr)
    changed = [u for u in uploads if args.force or not is_unchanged(u, index)]

    print(f"publish_dir: {config['publish_dir']}/")
    print(f"target:      s3://{bucket}/{prefix}")
    print(f"aws profile: {config.get('profile') or '(default session)'}")
    print(f"{len(uploads)} file(s) published, {len(changed)} to upload")
    print("this never deletes; removing a file here does not unpublish it")

    if not args.confirm:
        for upload in changed[:20]:
            print(f"  would upload  {upload.key}")
        if len(changed) > 20:
            print(f"  ... and {len(changed) - 20} more")
        print("\ndry run. re-run with --confirm to upload.")
        return 0

    if not changed:
        print("nothing to upload")
        return 0

    # A dry run tolerates a broken session, but an upload cannot. Report the
    # reason here instead of raising a traceback out of the pool.
    try:
        session = aws_session(config)
    except ImportError:
        sys.exit("boto3 is required to upload. Run: pip install boto3")
    except Exception as exc:  # noqa: BLE001 - stop before any upload
        sys.exit(f"cannot build an AWS session: {exc}")

    # Four waves, each only once the one before is complete: the data files (indexes,
    # tiles, images, styles), then the items, then the documents that link them
    # (collection.json, the READMEs), then catalog.json, which links the collections. So a collection never links an item that
    # is not there yet, and tools/sync.py can take a published item or collection that
    # matches its records as proof that what it depends on was published with it.
    waves = [[u for u in changed if publish_wave(u.key) == n] for n in range(4)]
    failed = []
    for n, wave in enumerate(waves):
        if failed:
            print(f"  holding back {sum(map(len, waves[n:]))} file(s) until the earlier ones upload",
                  file=sys.stderr)
            break
        failed = upload_all(session, bucket, wave, config)
    if failed:
        print(f"\n{len(failed)} of {len(changed)} file(s) failed:",
              file=sys.stderr)
        for key in sorted(failed):
            print(f"  {key}", file=sys.stderr)
        return 1
    print(f"\nuploaded {len(changed)} file(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
