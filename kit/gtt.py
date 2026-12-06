"""Convert a memory size into amdgpu GTT / TTM kernel parameters.

``ttm.pages_limit`` counts 4 KiB pages. ``amdgpu.gttsize`` is the older
knob, in MiB. Current amdgpu drivers deprecate ``gttsize`` and tell you
to set ``ttm.pages_limit`` instead. Neither value is a sysctl.
"""

from __future__ import annotations

PAGE_BYTES = 4096
KIB = 1024
MIB = 1024**2
GIB = 1024**3

_UNITS = {
    "KiB": KIB,
    "MiB": MIB,
    "GiB": GIB,
}


class SizeError(ValueError):
    """The size string is not a size this calculator accepts."""


def parse_size(text: str) -> int:
    """Parse ``112GiB``, ``512MiB``, or ``4KiB`` into bytes.

    Decimal ``GB`` is rejected on purpose. Kernel parameters are binary,
    and 112 GB (10^9) is not 112 GiB.
    """
    raw = text.strip().replace(" ", "")
    if raw.upper().endswith("GB") and not raw.endswith(("GiB", "MiB", "KiB")):
        raise SizeError(
            f"{text!r} uses decimal GB. Pass GiB, MiB, or KiB "
            "(112GiB is the binary size kernel parameters use)."
        )
    matched = None
    for suffix, factor in _UNITS.items():
        if raw.endswith(suffix):
            matched = (raw[: -len(suffix)], factor, suffix)
            break
    if matched is None:
        raise SizeError(
            f"could not parse {text!r}. Examples: 112GiB, 512MiB, 96GiB."
        )
    number_text, factor, suffix = matched
    if number_text == "" or number_text[0] in "+-":
        raise SizeError(f"size must be positive, got {text!r}.")
    try:
        number = float(number_text)
    except ValueError as exc:
        raise SizeError(f"could not parse {text!r}.") from exc
    if number <= 0:
        raise SizeError(f"size must be positive, got {text!r}.")
    nbytes = number * factor
    if abs(nbytes - round(nbytes)) > 1e-6:
        raise SizeError(f"{text!r} is not a whole number of bytes.")
    nbytes = int(round(nbytes))
    if nbytes % PAGE_BYTES != 0:
        raise SizeError(
            f"{text!r} is not a multiple of {PAGE_BYTES} bytes, "
            "so it is not a whole number of ttm pages."
        )
    if nbytes > 512 * GIB:
        raise SizeError(
            f"{text!r} is above 512 GiB. Refusing that as a likely typo."
        )
    return nbytes


def describe(nbytes: int) -> dict[str, int]:
    """Return page count and deprecated gttsize (MiB) for ``nbytes``."""
    if nbytes <= 0:
        raise SizeError("size must be positive.")
    if nbytes % PAGE_BYTES != 0:
        raise SizeError(
            f"{nbytes} bytes is not a multiple of {PAGE_BYTES}-byte pages."
        )
    pages = nbytes // PAGE_BYTES
    if nbytes % MIB != 0:
        gttsize_mib = None
    else:
        gttsize_mib = nbytes // MIB
    return {
        "bytes": nbytes,
        "pages": pages,
        "gttsize_mib": gttsize_mib,
    }


def describe_pages(pages: int) -> dict[str, int]:
    """Invert a ``ttm.pages_limit`` value back into bytes."""
    if isinstance(pages, bool) or not isinstance(pages, int):
        raise SizeError("pages must be an integer.")
    if pages <= 0:
        raise SizeError("pages must be positive.")
    if pages > (512 * GIB) // PAGE_BYTES:
        raise SizeError("pages value is above 512 GiB. Refusing that as a likely typo.")
    return describe(pages * PAGE_BYTES)


def headroom_note(nbytes: int) -> str | None:
    """Warn when a ceiling would leave little RAM on a 128 GiB machine.

    The note is planning advice, not a measurement.
    """
    if nbytes > 120 * GIB:
        return (
            "Above 120 GiB there is little RAM left for the OS on a 128 GiB "
            "machine if the GPU actually uses the whole ceiling. "
            "ttm.pages_limit is only a ceiling, not a reservation."
        )
    return None


def _format_gib(nbytes: int) -> str:
    gib = nbytes / GIB
    if abs(gib - round(gib)) < 1e-9:
        return f"{int(round(gib))} GiB"
    return f"{gib:.4f} GiB"


def format_report(info: dict[str, int], label: str) -> str:
    """Plain-text report for the CLI."""
    lines = [
        label,
        f"  size: {_format_gib(info['bytes'])}",
        f"  bytes: {info['bytes']}",
        f"  ttm.pages_limit={info['pages']}",
        "  # 4 KiB pages. Kernel command line. Not a sysctl.",
    ]
    if info["gttsize_mib"] is None:
        lines.append("  amdgpu.gttsize: (not a whole number of MiB)")
    else:
        lines.append(
            f"  amdgpu.gttsize={info['gttsize_mib']}"
            "  # MiB. Deprecated on current amdgpu; prefer ttm.pages_limit."
        )
    lines.append(
        "  ttm.page_pool_size is not printed as a recommendation."
    )
    note = headroom_note(info["bytes"])
    if note:
        lines.append(f"  note: {note}")
    return "\n".join(lines) + "\n"
