#!/usr/bin/env python3
"""dupes - find duplicate files and show how much space they waste.

Read-only by default: it prints what it found, and what deleting the extra
copies would free. Nothing is removed unless you pass --delete, and even then
it asks first.

    python3 dupes.py ~/Downloads
    python3 dupes.py ~/Pictures --min-size 1m --ext jpg,png
    python3 dupes.py ~/Downloads --delete

No dependencies, standard library only, works on Linux, macOS and Windows.
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

CHUNK = 1024 * 1024


class DuplicateGroup:
    """One set of files with identical content."""

    def __init__(self, size, digest, paths):
        self.size = size
        self.digest = digest
        self.paths = paths

    @property
    def copies(self):
        return len(self.paths)

    @property
    def wasted(self):
        return self.size * (len(self.paths) - 1)

    def extras(self):
        """Everything except the copy that is kept (the oldest one)."""
        return self.paths[1:]


def human_size(num):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            if unit == "B":
                return "%d B" % num
            return "%.1f %s" % (num, unit)
        num /= 1024.0


def parse_size(text):
    """'10' -> 10 bytes, '10k' -> 10240, '2m', '1g'."""
    text = str(text).strip().lower()
    units = {"": 1, "b": 1, "k": 1024, "kb": 1024, "m": 1024 ** 2,
             "mb": 1024 ** 2, "g": 1024 ** 3, "gb": 1024 ** 3}
    number = ""
    unit = ""
    for char in text:
        if char.isdigit() or char == ".":
            number += char
        else:
            unit += char
    if not number:
        raise ValueError("'%s' is not a size" % text)
    if unit not in units:
        raise ValueError("unknown size unit '%s' (use b, k, m or g)" % unit)
    return int(float(number) * units[unit])


def iter_files(root, min_size=1, extensions=None, skip_hidden=True):
    """Every regular file under root that passes the filters."""
    for dirpath, dirnames, filenames in os.walk(root):
        if skip_hidden:
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            if skip_hidden and name.startswith("."):
                continue
            path = Path(dirpath) / name
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                size = path.stat().st_size
            except OSError:
                continue
            if size < min_size:
                continue
            if extensions and path.suffix.lower().lstrip(".") not in extensions:
                continue
            yield path, size


def file_hash(path):
    """Content fingerprint. Same bytes, same hash, whatever the file is called."""
    digest = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as handle:
        while True:
            block = handle.read(CHUNK)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def find_duplicates(root, min_size=1, extensions=None, skip_hidden=True):
    """Groups of files with identical content, biggest waste first.

    Files are only hashed when another file of the same size exists, so a
    folder full of different files is read almost not at all.
    """
    root = Path(root)
    by_size = {}
    for path, size in iter_files(root, min_size, extensions, skip_hidden):
        by_size.setdefault(size, []).append(path)

    groups = []
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_hash = {}
        for path in paths:
            try:
                digest = file_hash(path)
            except OSError:
                continue
            by_hash.setdefault(digest, []).append(path)
        for digest, same in by_hash.items():
            if len(same) > 1:
                same.sort(key=lambda p: (p.stat().st_mtime, str(p)))
                groups.append(DuplicateGroup(size, digest, same))

    groups.sort(key=lambda group: group.wasted, reverse=True)
    return groups


def print_report(groups, root, show_all=False):
    if not groups:
        print("No duplicates found in %s." % root)
        return

    wasted = sum(group.wasted for group in groups)
    extra = sum(group.copies - 1 for group in groups)
    print("%d duplicate groups, %d extra copies, %s wasted" % (len(groups), extra, human_size(wasted)))
    print()

    limit = len(groups) if show_all else 10
    for index, group in enumerate(groups[:limit], start=1):
        print("%d. %s each, %d copies, %s wasted" % (index, human_size(group.size), group.copies, human_size(group.wasted)))
        print("   keep    %s" % group.paths[0])
        for path in group.paths[1:]:
            print("   remove  %s" % path)
        print()

    if len(groups) > limit:
        print("... and %d more groups (--all shows every one)." % (len(groups) - limit))
        print()


def delete_extras(groups, root, assume_yes=False):
    """Remove every copy except the oldest in each group.

    Only files inside the scanned folder are ever deleted; anything else that
    ends up in a group is skipped and reported.
    """
    root = Path(root).resolve()
    targets = []
    for group in groups:
        for path in group.extras():
            resolved = Path(path).resolve()
            if root not in resolved.parents and resolved != root:
                print("skip    %s (outside %s)" % (path, root), file=sys.stderr)
                continue
            targets.append(path)

    if not targets:
        return 0, 0

    freed = sum(path.stat().st_size for path in targets if path.exists())

    if not assume_yes:
        print("About to delete %d files and free %s." % (len(targets), human_size(freed)))
        answer = input("Type yes to continue: ").strip().lower()
        if answer not in ("yes", "y"):
            print("Nothing deleted.")
            return 0, 0

    deleted = 0
    for path in targets:
        try:
            path.unlink()
            deleted += 1
        except OSError as error:
            print("could not delete %s: %s" % (path, error), file=sys.stderr)
    return deleted, freed


def as_json(groups):
    return json.dumps(
        {
            "groups": [
                {
                    "size": group.size,
                    "wasted": group.wasted,
                    "copies": group.copies,
                    "keep": str(group.paths[0]),
                    "remove": [str(path) for path in group.paths[1:]],
                }
                for group in groups
            ],
            "wasted": sum(group.wasted for group in groups),
            "extra_copies": sum(group.copies - 1 for group in groups),
        },
        indent=2,
    )


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dupes",
        description="Find duplicate files and see how much space they waste.",
    )
    parser.add_argument("path", nargs="?", default=".", help="folder to scan (default: current folder)")
    parser.add_argument("--min-size", default="1", help="ignore files smaller than this, e.g. 1k or 1m (default: 1 byte)")
    parser.add_argument("--ext", default="", help="only these extensions, comma separated, e.g. jpg,png")
    parser.add_argument("--all", action="store_true", help="print every group, not just the ten biggest")
    parser.add_argument("--hidden", action="store_true", help="include hidden files and folders")
    parser.add_argument("--json", action="store_true", help="machine readable output")
    parser.add_argument("--delete", action="store_true", help="delete the extra copies, keeping the oldest of each group")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation question (use with --delete)")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    root = Path(args.path)
    if not root.is_dir():
        print("Not a folder: %s" % root, file=sys.stderr)
        return 2

    try:
        min_size = parse_size(args.min_size)
    except ValueError as error:
        print("Bad --min-size: %s" % error, file=sys.stderr)
        return 2

    extensions = {part.strip().lower().lstrip(".") for part in args.ext.split(",") if part.strip()}

    groups = find_duplicates(root, min_size=min_size, extensions=extensions or None, skip_hidden=not args.hidden)

    if args.json:
        print(as_json(groups))
    else:
        print_report(groups, root, show_all=args.all)

    if args.delete and groups:
        deleted, freed = delete_extras(groups, root, assume_yes=args.yes)
        if deleted:
            print("Deleted %d files, freed %s." % (deleted, human_size(freed)))
    elif groups:
        print("Nothing deleted. Run with --delete to remove the extra copies.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
