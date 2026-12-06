#!/usr/bin/env python3
"""Print ttm.pages_limit for a memory size, or invert a page count.

Does not edit GRUB, sysctl, or modprobe. The numbers are arithmetic.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kit.gtt import SizeError, describe, describe_pages, format_report, parse_size


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Convert GiB/MiB into ttm.pages_limit (4 KiB pages) and the "
            "deprecated amdgpu.gttsize (MiB). Does not change the system."
        )
    )
    parser.add_argument(
        "size",
        nargs="?",
        help="Size to convert, for example 112GiB or 512MiB. Decimal GB is rejected.",
    )
    parser.add_argument(
        "--pages",
        type=int,
        help="Invert an existing ttm.pages_limit value (4 KiB pages).",
    )
    args = parser.parse_args(argv)
    if (args.size is None) == (args.pages is None):
        parser.error("pass a size (112GiB) or --pages N, not both.")
    try:
        if args.pages is not None:
            info = describe_pages(args.pages)
            label = f"{args.pages} pages"
        else:
            info = describe(parse_size(args.size))
            label = args.size.strip()
    except SizeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    sys.stdout.write(format_report(info, label))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
