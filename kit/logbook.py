"""Append benchmark rows the user measured.

The logbook stores numbers it is given. It does not run llama.cpp, Ollama,
or LM Studio, and it has no built-in speed for any model.
"""

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from pathlib import Path

FIELDS = [
    "recorded_at_utc",
    "model",
    "quantization",
    "weight_size",
    "context_tokens",
    "test",
    "prompt_tok_s",
    "gen_tok_s",
    "backend",
    "gpu_layers",
    "os",
    "kernel",
    "memory_note",
    "notes",
]

SYNTHETIC_MARK = "SYNTHETIC PARSER FIXTURE"

_SPEED = re.compile(r"([0-9]+(?:\.[0-9]+)?)")
_OLLAMA_RATE = re.compile(
    r"^(prompt eval rate|eval rate):\s*([0-9]+(?:\.[0-9]+)?)\s*tokens/s",
    re.IGNORECASE,
)


class LogError(ValueError):
    """The row or the log file cannot be used as-is."""


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _reject_multiline(value: str, field: str) -> str:
    if "\n" in value or "\r" in value:
        raise LogError(f"{field} must be a single line.")
    return value


def sanitize_cell(value: str) -> str:
    """Keep spreadsheet formula characters from being the first character."""
    text = _reject_multiline(value.strip(), "field")
    if text[:1] in {"=", "+", "@"} or (text.startswith("-") and not _looks_numeric(text)):
        return "'" + text
    return text


def _looks_numeric(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


def parse_speed(text: str, field: str) -> str:
    """Accept a positive finite tokens/second value and normalize it."""
    raw = text.strip()
    if not raw:
        raise LogError(f"{field} is empty.")
    try:
        value = float(raw)
    except ValueError as exc:
        raise LogError(f"{field} must be a number of tokens/second, got {text!r}.") from exc
    if value != value or value in {float("inf"), float("-inf")}:
        raise LogError(f"{field} must be finite.")
    if value <= 0:
        raise LogError(f"{field} must be greater than zero.")
    if value > 1_000_000:
        raise LogError(
            f"{field} is above 1,000,000 tokens/second. "
            "Refusing that as a likely typo."
        )
    return format(value, ".10g")


def parse_optional_int(text: str | None, field: str, upper: int) -> str:
    if text is None or text == "":
        return ""
    raw = text.strip()
    if not raw.isdigit():
        raise LogError(f"{field} must be a non-negative integer, got {text!r}.")
    value = int(raw)
    if value > upper:
        raise LogError(f"{field} is unreasonably large ({value}).")
    return str(value)


def blank_row() -> dict[str, str]:
    return {field: "" for field in FIELDS}


def build_row(
    *,
    model: str,
    quantization: str = "",
    weight_size: str = "",
    context_tokens: str = "",
    test: str = "",
    prompt_tok_s: str = "",
    gen_tok_s: str = "",
    backend: str = "",
    gpu_layers: str = "",
    os_name: str = "",
    kernel: str = "",
    memory_note: str = "",
    notes: str = "",
    recorded_at: str | None = None,
) -> dict[str, str]:
    """Validate one measured row. At least one speed is required."""
    row = blank_row()
    model_text = sanitize_cell(model)
    if not model_text:
        raise LogError("model is required.")
    row["model"] = model_text
    row["quantization"] = sanitize_cell(quantization)
    row["weight_size"] = sanitize_cell(weight_size)
    row["context_tokens"] = parse_optional_int(context_tokens, "context", 10_000_000)
    row["test"] = sanitize_cell(test)
    row["prompt_tok_s"] = parse_speed(prompt_tok_s, "prompt_tok_s") if prompt_tok_s else ""
    row["gen_tok_s"] = parse_speed(gen_tok_s, "gen_tok_s") if gen_tok_s else ""
    if not row["prompt_tok_s"] and not row["gen_tok_s"]:
        raise LogError("provide prompt_tok_s or gen_tok_s (a number you measured).")
    row["backend"] = sanitize_cell(backend)
    row["gpu_layers"] = parse_optional_int(gpu_layers, "gpu_layers", 10_000)
    row["os"] = sanitize_cell(os_name)
    row["kernel"] = sanitize_cell(kernel)
    row["memory_note"] = sanitize_cell(memory_note)
    row["notes"] = sanitize_cell(notes)
    row["recorded_at_utc"] = _recorded_at(recorded_at)
    return row


def _recorded_at(value: str | None) -> str:
    if value is None or value == "":
        return utc_now()
    text = value.strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", text):
        raise LogError(
            "recorded_at must look like 2026-12-06T00:00:00Z "
            f"(got {value!r})."
        )
    return text


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if not stripped.startswith("|"):
        return []
    return [cell.strip() for cell in stripped.strip("|").split("|")]


def _is_separator(cells: list[str]) -> bool:
    if not cells:
        return False
    return all(re.fullmatch(r":?-{3,}:?", cell or "") for cell in cells)


def _mean_speed(cell: str) -> str:
    match = _SPEED.search(cell.replace(",", ""))
    if match is None:
        raise LogError(f"could not read a tokens/second value from {cell!r}.")
    return parse_speed(match.group(1), "t/s")


def parse_llama_bench(text: str) -> list[dict[str, str]]:
    """Parse a llama-bench pipe table. Unknown test names are skipped."""
    lines = text.splitlines()
    header_index = None
    headers: list[str] = []
    for index, line in enumerate(lines):
        cells = [cell.strip().lower() for cell in _split_table_row(line)]
        if "model" in cells and "test" in cells and any(cell in {"t/s", "ts"} or "t/s" in cell for cell in cells):
            headers = cells
            header_index = index
            break
    if header_index is None:
        raise LogError(
            "no llama-bench table found. Paste the default pipe table "
            "(a header row containing model, test, and t/s)."
        )
    speed_key = next(cell for cell in headers if "t/s" in cell)
    parsed: list[dict[str, str]] = []
    for line in lines[header_index + 1 :]:
        cells = _split_table_row(line)
        if not cells:
            if parsed:
                break
            continue
        if _is_separator(cells):
            continue
        if len(cells) < len(headers):
            continue
        record = dict(zip(headers, cells))
        test_name = record.get("test", "")
        kind = _speed_kind(test_name)
        if kind is None:
            continue
        speed = _mean_speed(record[speed_key])
        parsed.append(
            {
                "model": record.get("model", ""),
                "weight_size": record.get("size", ""),
                "backend": record.get("backend", ""),
                "gpu_layers": _digits_only(record.get("ngl", "")),
                "test": test_name,
                "prompt_tok_s": speed if kind == "prompt" else "",
                "gen_tok_s": speed if kind == "gen" else "",
                "notes": _params_note(record.get("params", "")),
            }
        )
    if not parsed:
        raise LogError("the llama-bench table had no pp* or tg* rows.")
    return _merge_prompt_and_gen(parsed)


def _digits_only(text: str) -> str:
    stripped = text.strip()
    return stripped if stripped.isdigit() else ""


def _params_note(params: str) -> str:
    text = params.strip()
    if not text:
        return ""
    return f"params={text}"


def _speed_kind(test_name: str) -> str | None:
    name = test_name.strip().lower()
    if name.startswith("pp"):
        return "prompt"
    if name.startswith("tg"):
        return "gen"
    return None


def _merge_key(row: dict[str, str]) -> tuple[str, str, str, str]:
    return (row["model"], row["weight_size"], row["backend"], row["gpu_layers"])


def _merge_prompt_and_gen(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    merged: list[dict[str, str]] = []
    for row in rows:
        if merged and _can_merge(merged[-1], row):
            target = merged[-1]
            if row["prompt_tok_s"] and not target["prompt_tok_s"]:
                target["prompt_tok_s"] = row["prompt_tok_s"]
            if row["gen_tok_s"] and not target["gen_tok_s"]:
                target["gen_tok_s"] = row["gen_tok_s"]
            target["test"] = f"{target['test']}+{row['test']}"
            continue
        merged.append(dict(row))
    return merged


def _can_merge(left: dict[str, str], right: dict[str, str]) -> bool:
    if _merge_key(left) != _merge_key(right):
        return False
    if left["prompt_tok_s"] and right["prompt_tok_s"]:
        return False
    if left["gen_tok_s"] and right["gen_tok_s"]:
        return False
    return bool(left["prompt_tok_s"] or left["gen_tok_s"]) and bool(
        right["prompt_tok_s"] or right["gen_tok_s"]
    )


def parse_ollama_verbose(text: str) -> dict[str, str]:
    """Pull prompt-eval and eval rates from ``ollama run --verbose`` text."""
    prompt = ""
    gen = ""
    for line in text.splitlines():
        match = _OLLAMA_RATE.match(line.strip())
        if match is None:
            continue
        label, value = match.group(1).lower(), match.group(2)
        if label.startswith("prompt"):
            prompt = parse_speed(value, "prompt_tok_s")
        else:
            gen = parse_speed(value, "gen_tok_s")
    if not prompt and not gen:
        raise LogError(
            "no Ollama eval-rate lines found. Expected 'prompt eval rate:' "
            "and/or 'eval rate:' in tokens/s."
        )
    return {
        "model": "",
        "prompt_tok_s": prompt,
        "gen_tok_s": gen,
        "backend": "",
        "test": "ollama-verbose",
    }


def parse_import(text: str, fmt: str, allow_synthetic: bool) -> list[dict[str, str]]:
    if SYNTHETIC_MARK in text and not allow_synthetic:
        raise LogError(
            "this file is marked as a synthetic parser fixture. "
            "It is not a measurement, so it was not imported. "
            "Tests pass --allow-synthetic; real logs should not."
        )
    chosen = fmt
    if chosen == "auto":
        if "| " in text and "t/s" in text:
            chosen = "llama-bench"
        elif "eval rate:" in text.lower():
            chosen = "ollama"
        else:
            raise LogError(
                "could not tell whether this is llama-bench or Ollama output. "
                "Pass --format llama-bench or --format ollama."
            )
    if chosen == "llama-bench":
        return parse_llama_bench(text)
    if chosen == "ollama":
        return [parse_ollama_verbose(text)]
    raise LogError(f"unknown format {fmt!r}.")


def apply_overrides(row: dict[str, str], overrides: dict[str, str]) -> dict[str, str]:
    """Fill blanks from the import, then let explicit CLI fields win."""
    model = overrides.get("model") or row.get("model") or ""
    notes = row.get("notes") or ""
    extra = overrides.get("notes") or ""
    if extra and notes:
        notes = f"{notes}; {extra}"
    elif extra:
        notes = extra
    return build_row(
        model=model,
        quantization=overrides.get("quantization") or "",
        weight_size=overrides.get("weight_size") or row.get("weight_size") or "",
        context_tokens=overrides.get("context_tokens") or "",
        test=overrides.get("test") or row.get("test") or "",
        prompt_tok_s=overrides.get("prompt_tok_s") or row.get("prompt_tok_s") or "",
        gen_tok_s=overrides.get("gen_tok_s") or row.get("gen_tok_s") or "",
        backend=overrides.get("backend") or row.get("backend") or "",
        gpu_layers=overrides.get("gpu_layers") or row.get("gpu_layers") or "",
        os_name=overrides.get("os") or "",
        kernel=overrides.get("kernel") or "",
        memory_note=overrides.get("memory_note") or "",
        notes=notes,
        recorded_at=overrides.get("recorded_at"),
    )


def load_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise LogError(f"{path} has no header.")
        fields = list(reader.fieldnames)
        if fields != FIELDS:
            raise LogError(
                f"{path} header is {fields}, expected {FIELDS}. "
                "Refusing to append to a different schema."
            )
        rows = []
        for raw in reader:
            row = {field: (raw.get(field) or "") for field in FIELDS}
            rows.append(row)
        return rows


def append_rows(path: Path, rows: list[dict[str, str]]) -> None:
    if not rows:
        raise LogError("no rows to write.")
    if path.exists() and path.stat().st_size > 0:
        load_rows(path)
        write_header = False
    else:
        write_header = True
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        if write_header:
            writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in FIELDS})


def render_markdown(rows: list[dict[str, str]], source: str) -> str:
    """Render a view of the CSV. The CSV remains the record."""
    lines = [
        "# Benchmark log",
        "",
        "View of the CSV log. Edit the CSV (or rerun `log_benchmark.py`) "
        "and render again. Do not type speeds in by hand here.",
        "",
        f"Source: `{source}`",
        "",
        "No token rates in this file were measured by the author of this "
        "repository unless a row says who ran it and on which machine.",
        "",
    ]
    if not rows:
        lines.append("No measurements recorded.")
        lines.append("")
    header = "| " + " | ".join(FIELDS) + " |"
    rule = "| " + " | ".join("---" for _ in FIELDS) + " |"
    lines.append(header)
    lines.append(rule)
    for row in rows:
        cells = [((row.get(field) or "").replace("|", "/")) for field in FIELDS]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)
