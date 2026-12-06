#!/usr/bin/env python3
"""Print memory and amdgpu GTT facts this OS exposes. Read-only.

On a machine without amdgpu the report says so. It never fills in
Ryzen AI Max memory numbers.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kit.hostmem import format_json, format_report, read_host


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only memory / GTT report. Does not measure tokens/second."
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the same facts as JSON. Null means the file was not present.",
    )
    parser.add_argument(
        "--root",
        default="/",
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args(argv)
    info = read_host(args.root)
    if args.json:
        sys.stdout.write(format_json(info))
    else:
        sys.stdout.write(format_report(info))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
