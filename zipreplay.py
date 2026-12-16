"""Rebuild a source ZIP from an explicit allowlist and compare every output byte."""
import argparse
import hashlib
import json
import shutil
import stat
import sys
import tempfile
import unicodedata
import zipfile
from pathlib import Path

FIXED = (1980, 1, 1, 0, 0, 0)
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {
    prefix + str(i) for i in range(1, 10) for prefix in ("COM", "LPT")}


def allowed(root, names):
    base = Path(root).resolve(strict=True)
    if not base.is_dir() or not isinstance(names, list) or not names:
        raise ValueError("provide a directory and a nonempty JSON array")
    seen, files = {}, []
    for name in names:
        if not isinstance(name, str) or unicodedata.normalize("NFC", name) != name:
            raise ValueError("expected NFC file names")
        p = base
        for part in name.split("/"):
            if (not part or part.endswith((" ", ".")) or part.split(".")[0].upper() in RESERVED
                    or any(c in '<>:"\\|?*' or ord(c) < 32 for c in part)):
                raise ValueError(f"nonportable name: {name!r}")
            p = p / part
            if p.is_symlink() or getattr(p.lstat(), "st_file_attributes", 0) & 1024:
                raise ValueError(f"linked path: {name}")
            rel = p.relative_to(base).as_posix()
            old = seen.setdefault(rel.casefold(), rel)
            if old != rel:
                raise ValueError(f"conflicting spelling: {old} and {rel}")
        if not p.is_file() or not p.resolve(strict=True).is_relative_to(base):
            raise ValueError(f"expected a regular file: {name}")
        files.append((name, p))
    if len({name for name, _ in files}) != len(files):
        raise ValueError("duplicate path in manifest")
    return sorted(files)


def digest(f):
    h = hashlib.sha256()
    for chunk in iter(lambda: f.read(1024*1024), b""):
        h.update(chunk)
    return h.hexdigest()


def build(root, names, stream):
    members = []
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as z:
        for name, p in allowed(root, names):
            info = zipfile.ZipInfo(name, date_time=FIXED)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            before = p.stat()
            info.file_size = before.st_size
            h = hashlib.sha256()
            with p.open("rb") as inp, z.open(info, "w") as writer:
                for chunk in iter(lambda: inp.read(1024*1024), b""):
                    h.update(chunk)
                    writer.write(chunk)
            after = p.stat()
            if (after.st_size != info.file_size or after.st_size != before.st_size
                    or before.st_mtime_ns != after.st_mtime_ns):
                raise ValueError(f"input changed during build: {name}")
            members.append({"name": name, "size": info.file_size, "sha256": h.hexdigest()})
    stream.seek(0)
    return {"sha256": digest(stream), "members": members}


def run(command, root, manifest, archive):
    names = json.loads(manifest.read_text(encoding="utf-8-sig"))
    if command == "pack" and archive.exists():
        raise FileExistsError("choose a new archive name")
    with tempfile.TemporaryFile() as spool:
        result = build(root, names, spool)
        spool.seek(0)
        if command == "pack":
            with archive.open("xb") as output:
                shutil.copyfileobj(spool, output)
        with archive.open("rb") as saved:
            actual = digest(saved)
        result["archive_sha256"] = actual
        result["ok"] = result["sha256"] == actual
        if not result["ok"]:
            with archive.open("rb") as saved:
                pos = 0
                while True:
                    a, b = spool.read(65536), saved.read(65536)
                    if a != b:
                        pos += next((i for i, pair in enumerate(zip(a, b)) if pair[0] != pair[1]),
                                    min(len(a), len(b)))
                        break
                    if not a:
                        break
                    pos += len(a)
                result["first_difference"] = pos
        return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("pack", "verify"))
    p.add_argument("root", type=Path)
    p.add_argument("manifest", type=Path)
    p.add_argument("archive", type=Path)
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        result = run(args.command, args.root, args.manifest, args.archive)
    except (ValueError, OSError, zipfile.LargeZipFile) as e:
        p.error(str(e))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(len(result["members"]), "files, expected SHA-256", result["sha256"])
        if result["ok"]:
            print("Archive matches.")
        else:
            print("Actual", result["archive_sha256"], "first differing byte", result["first_difference"])
    return int(not result["ok"])


if __name__ == "__main__":
    sys.exit(main())
