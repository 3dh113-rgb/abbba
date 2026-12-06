#!/usr/bin/env python3
"""Record a benchmark you already ran.

This script does not launch a model. `add` stores flags you pass.
`import` reads a llama-bench table or Ollama --verbose text you saved.
Speeds stay empty unless they were in that input.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kit.hostmem import memory_note, read_host
from kit.logbook import (
    FIELDS,
    LogError,
    append_rows,
    apply_overrides,
    build_row,
    load_rows,
    parse_import,
    render_markdown,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOG = REPO_ROOT / "logs" / "local" / "benchmarks.csv"


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--model", help="Model name or file name you ran.")
    parser.add_argument("--quant", default="", help="Quantization, for example Q4_K_M.")
    parser.add_argument("--context", default="", help="Context length in tokens.")
    parser.add_argument("--backend", default="", help="Vulkan, ROCm, CPU, or the tool's own label.")
    parser.add_argument("--gpu-layers", default="", help="Layers offloaded to the GPU.")
    parser.add_argument(
        "--memory-note",
        default="",
        help='VRAM or GTT setting, for example "Adrenalin VGM 96GB dedicated".',
    )
    parser.add_argument("--os", default="", help="Operating system label. Overrides --capture-host.")
    parser.add_argument("--kernel", default="", help="Kernel or driver note. Overrides --capture-host.")
    parser.add_argument("--notes", default="", help="Power limit, flash attention, KV cache type, and so on.")
    parser.add_argument(
        "--recorded-at",
        default="",
        help="UTC timestamp like 2026-12-06T00:00:00Z. Default is now.",
    )
    parser.add_argument(
        "--capture-host",
        action="store_true",
        help="Fill empty OS, kernel, and memory-note fields from this machine. Never fills tokens/second.",
    )
    parser.add_argument(
        "--log",
        type=Path,
        default=DEFAULT_LOG,
        help=f"CSV to append to (default: {DEFAULT_LOG}).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the row(s) and do not write.",
    )


def _overrides(args: argparse.Namespace) -> dict[str, str]:
    overrides = {
        "model": args.model or "",
        "quantization": args.quant or "",
        "context_tokens": args.context or "",
        "backend": args.backend or "",
        "gpu_layers": args.gpu_layers or "",
        "memory_note": args.memory_note or "",
        "os": args.os or "",
        "kernel": args.kernel or "",
        "notes": args.notes or "",
        "recorded_at": args.recorded_at or "",
    }
    if args.capture_host:
        info = read_host("/")
        overrides["os"] = overrides["os"] or (info.get("os") or "")
        overrides["kernel"] = overrides["kernel"] or (info.get("kernel") or "")
        overrides["memory_note"] = overrides["memory_note"] or memory_note(info)
    return overrides


def _print_rows(rows: list[dict[str, str]]) -> None:
    print("\t".join(FIELDS))
    for row in rows:
        print("\t".join(row[field] for field in FIELDS))


def _write(args: argparse.Namespace, rows: list[dict[str, str]]) -> int:
    if args.dry_run:
        print(f"dry-run: {len(rows)} row(s), nothing written")
        _print_rows(rows)
        return 0
    append_rows(args.log, rows)
    print(f"appended {len(rows)} row(s) to {args.log}")
    return 0


def _command_add(args: argparse.Namespace) -> int:
    overrides = _overrides(args)
    row = build_row(
        model=overrides["model"],
        quantization=overrides["quantization"],
        context_tokens=overrides["context_tokens"],
        test=args.test or "",
        prompt_tok_s=args.prompt_tok_s or "",
        gen_tok_s=args.gen_tok_s or "",
        backend=overrides["backend"],
        gpu_layers=overrides["gpu_layers"],
        os_name=overrides["os"],
        kernel=overrides["kernel"],
        memory_note=overrides["memory_note"],
        notes=overrides["notes"],
        recorded_at=overrides["recorded_at"] or None,
    )
    return _write(args, [row])


def _command_import(args: argparse.Namespace) -> int:
    text = args.file.read_text(encoding="utf-8")
    parsed = parse_import(text, args.format, allow_synthetic=args.allow_synthetic)
    overrides = _overrides(args)
    rows = [apply_overrides(item, overrides) for item in parsed]
    return _write(args, rows)


def _command_render(args: argparse.Namespace) -> int:
    rows = load_rows(args.log)
    body = render_markdown(rows, str(args.log))
    if args.markdown is None:
        sys.stdout.write(body)
        return 0
    args.markdown.parent.mkdir(parents=True, exist_ok=True)
    args.markdown.write_text(body, encoding="utf-8")
    print(f"wrote {args.markdown} ({len(rows)} data row(s))")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Record tokens/second you measured. Does not run inference."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="Append one row from flags you pass.")
    _add_common(add)
    add.add_argument("--prompt-tok-s", default="", help="Prompt/prefill tokens per second you measured.")
    add.add_argument("--gen-tok-s", default="", help="Generation tokens per second you measured.")
    add.add_argument("--test", default="", help="Short test name, for example tg128 or a fixed prompt.")
    add.set_defaults(func=_command_add)

    imp = sub.add_parser("import", help="Append rows parsed from a saved tool log.")
    _add_common(imp)
    imp.add_argument("--file", type=Path, required=True, help="Saved llama-bench or Ollama output.")
    imp.add_argument(
        "--format",
        choices=("auto", "llama-bench", "ollama"),
        default="auto",
    )
    imp.add_argument(
        "--allow-synthetic",
        action="store_true",
        help="Permit files marked SYNTHETIC PARSER FIXTURE. For tests, not for real logs.",
    )
    imp.set_defaults(func=_command_import)

    render = sub.add_parser("render", help="Render a CSV log as Markdown.")
    render.add_argument("--log", type=Path, required=True, help="CSV log to read.")
    render.add_argument(
        "--markdown",
        type=Path,
        help="Write the view here. Prints to stdout when omitted.",
    )
    render.set_defaults(func=_command_render)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except LogError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
