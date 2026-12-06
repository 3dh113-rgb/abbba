"""Read memory and amdgpu GTT figures the running OS actually exposes.

Missing sysfs nodes stay missing. This module never fills in a Strix Halo
memory map for a machine that does not have one.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

PAGE_BYTES = 4096
GIB = 1024**3

_CARD_DIR = re.compile(r"^card\d+$")
_PRETTY = re.compile(r'^PRETTY_NAME=("?)(.*)\1$')
_MEMTOTAL = re.compile(r"^MemTotal:\s+(\d+)\s+kB$", re.MULTILINE)


def format_bytes(nbytes: int) -> str:
    """Format bytes as GiB. Whole values stay whole."""
    gib = nbytes / GIB
    if abs(gib - round(gib)) < 1e-6:
        return f"{int(round(gib))} GiB"
    return f"{gib:.2f} GiB"


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _read_int(path: Path) -> int | None:
    text = _read_text(path)
    if text is None:
        return None
    token = text.strip().split()
    if not token:
        return None
    try:
        return int(token[0])
    except ValueError:
        return None


def _os_release(root: Path) -> str | None:
    text = _read_text(root / "etc" / "os-release")
    if text is None:
        return None
    for line in text.splitlines():
        match = _PRETTY.match(line.strip())
        if match:
            return match.group(2)
    return None


def _mem_total_bytes(root: Path) -> int | None:
    text = _read_text(root / "proc" / "meminfo")
    if text is None:
        return None
    match = _MEMTOTAL.search(text)
    if match is None:
        return None
    return int(match.group(1)) * 1024


def _drm_cards(root: Path) -> list[dict]:
    drm = root / "sys" / "class" / "drm"
    if not drm.is_dir():
        return []
    cards = []
    try:
        names = sorted(entry.name for entry in drm.iterdir())
    except OSError:
        return []
    for name in names:
        if _CARD_DIR.match(name) is None:
            continue
        device = drm / name / "device"
        gtt_total = _read_int(device / "mem_info_gtt_total")
        gtt_used = _read_int(device / "mem_info_gtt_used")
        vram_total = _read_int(device / "mem_info_vram_total")
        vram_used = _read_int(device / "mem_info_vram_used")
        if all(value is None for value in (gtt_total, gtt_used, vram_total, vram_used)):
            continue
        cards.append(
            {
                "name": name,
                "gtt_total_bytes": gtt_total,
                "gtt_used_bytes": gtt_used,
                "vram_total_bytes": vram_total,
                "vram_used_bytes": vram_used,
            }
        )
    return cards


def read_host(root: Path | str = "/") -> dict:
    """Collect host facts under ``root`` (use ``/`` on a real machine)."""
    root = Path(root)
    pages = _read_int(root / "sys" / "module" / "ttm" / "parameters" / "pages_limit")
    pool = _read_int(root / "sys" / "module" / "ttm" / "parameters" / "page_pool_size")
    gttsize = _read_int(root / "sys" / "module" / "amdgpu" / "parameters" / "gttsize")
    kernel_text = _read_text(root / "proc" / "sys" / "kernel" / "osrelease")
    kernel = kernel_text.strip() if kernel_text else None
    return {
        "os": _os_release(root),
        "kernel": kernel or None,
        "mem_total_bytes": _mem_total_bytes(root),
        "ttm_pages_limit": pages,
        "ttm_page_pool_size": pool,
        "amdgpu_gttsize_mib": gttsize,
        "gpus": _drm_cards(root),
    }


def _clean_kernel(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def memory_note(info: dict) -> str:
    """One line for the benchmark log. Only includes values that were read."""
    parts: list[str] = []
    total = info.get("mem_total_bytes")
    if total is not None:
        parts.append(f"MemTotal {format_bytes(total)}")
    pages = info.get("ttm_pages_limit")
    if pages is not None and pages >= 0:
        parts.append(f"ttm.pages_limit={pages} ({format_bytes(pages * PAGE_BYTES)})")
    elif pages is not None:
        parts.append(f"ttm.pages_limit={pages}")
    gttsize = info.get("amdgpu_gttsize_mib")
    if gttsize is not None:
        parts.append(f"amdgpu.gttsize={gttsize}")
    gpus = info.get("gpus") or []
    if gpus:
        for gpu in gpus:
            name = gpu["name"]
            if gpu.get("gtt_total_bytes") is not None:
                parts.append(f"{name} GTT {format_bytes(gpu['gtt_total_bytes'])}")
            if gpu.get("vram_total_bytes") is not None:
                parts.append(
                    f"{name} VRAM aperture {format_bytes(gpu['vram_total_bytes'])}"
                )
    else:
        parts.append("amdgpu sysfs not present")
    return "; ".join(parts)


def format_report(info: dict) -> str:
    """Multi-line read-only report."""
    kernel = _clean_kernel(info.get("kernel"))
    lines = [
        "Host memory (read-only).",
        "This report does not include tokens/second.",
        f"OS: {info.get('os') or 'unknown'}",
        f"Kernel: {kernel or 'unknown'}",
    ]
    total = info.get("mem_total_bytes")
    if total is None:
        lines.append("MemTotal: unknown")
    else:
        lines.append(f"MemTotal: {format_bytes(total)} ({total} bytes)")
    pages = info.get("ttm_pages_limit")
    if pages is None:
        lines.append("ttm.pages_limit: not present")
    else:
        extra = ""
        if pages >= 0:
            extra = f" ({format_bytes(pages * PAGE_BYTES)})"
        lines.append(f"ttm.pages_limit: {pages}{extra}")
    pool = info.get("ttm_page_pool_size")
    if pool is None:
        lines.append("ttm.page_pool_size: not present")
    else:
        lines.append(f"ttm.page_pool_size: {pool}")
    gttsize = info.get("amdgpu_gttsize_mib")
    if gttsize is None:
        lines.append("amdgpu.gttsize parameter: not present")
    else:
        lines.append(
            f"amdgpu.gttsize parameter: {gttsize} MiB "
            "(raw sysfs value; -1 usually means the parameter was not set)"
        )
    gpus = info.get("gpus") or []
    if not gpus:
        lines.append("DRM amdgpu memory files: not present")
        lines.append(
            "No amdgpu GTT sysfs on this machine. A Linux host with the "
            "amdgpu driver exposes these files under /sys. Windows Variable "
            "Graphics Memory does not show up here; write that setting into "
            "the benchmark log by hand."
        )
    else:
        for gpu in gpus:
            lines.append(f"DRM {gpu['name']}:")
            for key, label in (
                ("vram_total_bytes", "VRAM aperture total"),
                ("vram_used_bytes", "VRAM aperture used"),
                ("gtt_total_bytes", "GTT total"),
                ("gtt_used_bytes", "GTT used"),
            ):
                value = gpu.get(key)
                if value is None:
                    lines.append(f"  {label}: unknown")
                else:
                    lines.append(f"  {label}: {format_bytes(value)} ({value} bytes)")
    return "\n".join(lines) + "\n"


def format_json(info: dict) -> str:
    """Stable JSON for the same facts. Null means 'not exposed'."""
    payload = dict(info)
    payload["kernel"] = _clean_kernel(info.get("kernel"))
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
