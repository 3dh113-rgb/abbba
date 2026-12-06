"""Unit tests for the Strix Halo kit. Fixtures are synthetic, not timings."""

from __future__ import annotations

import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kit.gtt import describe, headroom_note, parse_size  # noqa: E402
from kit.hostmem import format_report, memory_note, read_host  # noqa: E402
from kit.logbook import (  # noqa: E402
    FIELDS,
    LogError,
    append_rows,
    build_row,
    load_rows,
    parse_import,
    render_markdown,
)

PY = sys.executable
FIXTURES = ROOT / "tests" / "fixtures"


def run_script(script: str, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [PY, str(ROOT / "scripts" / script), *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


class GttTests(unittest.TestCase):
    def test_known_ceilings(self) -> None:
        expected = {
            "96GiB": (96 * 1024**3, 25_165_824, 98_304),
            "112GiB": (112 * 1024**3, 29_360_128, 114_688),
            "120GiB": (120 * 1024**3, 31_457_280, 122_880),
        }
        for text, (nbytes, pages, mib) in expected.items():
            info = describe(parse_size(text))
            self.assertEqual(info["bytes"], nbytes)
            self.assertEqual(info["pages"], pages)
            self.assertEqual(info["gttsize_mib"], mib)
            self.assertEqual(info["pages"] * 4096, nbytes)

    def test_example_file_matches_calculator(self) -> None:
        text = (ROOT / "config" / "linux-gtt-cmdline.example.txt").read_text(encoding="utf-8")
        self.assertIn("not a sysctl", text)
        pages = {}
        mib = {}
        for line in text.splitlines():
            if line.startswith("# pages "):
                size, value = line.removeprefix("# pages ").split(" = ")
                pages[size] = int(value)
            if line.startswith("# gttsize_mib "):
                size, value = line.removeprefix("# gttsize_mib ").split(" = ")
                mib[size] = int(value)
        self.assertEqual(set(pages), {"96GiB", "112GiB", "120GiB"})
        for size, page_count in pages.items():
            info = describe(parse_size(size))
            self.assertEqual(page_count, info["pages"])
            self.assertEqual(mib[size], info["gttsize_mib"])

    def test_rejects_decimal_gb(self) -> None:
        with self.assertRaises(Exception):
            parse_size("112GB")

    def test_headroom_note_only_when_tight(self) -> None:
        self.assertIsNone(headroom_note(parse_size("112GiB")))
        self.assertIsNotNone(headroom_note(parse_size("128GiB")))

    def test_cli(self) -> None:
        good = run_script("gtt_pages.py", ["112GiB"])
        self.assertEqual(good.returncode, 0, good.stderr)
        self.assertIn("ttm.pages_limit=29360128", good.stdout)
        self.assertIn("amdgpu.gttsize=114688", good.stdout)
        self.assertIn("Not a sysctl", good.stdout)
        bad = run_script("gtt_pages.py", ["112GB"])
        self.assertEqual(bad.returncode, 2)
        self.assertIn("GiB", bad.stderr)
        inverted = run_script("gtt_pages.py", ["--pages", "29360128"])
        self.assertEqual(inverted.returncode, 0, inverted.stderr)
        self.assertIn("112 GiB", inverted.stdout)
        tight = run_script("gtt_pages.py", ["128GiB"])
        self.assertEqual(tight.returncode, 0, tight.stderr)
        self.assertIn("Above 120 GiB", tight.stdout)


class HostMemTests(unittest.TestCase):
    def test_fake_sysfs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "etc").mkdir()
            (root / "etc" / "os-release").write_text(
                'PRETTY_NAME="Fixture OS"\n', encoding="utf-8"
            )
            (root / "proc" / "sys" / "kernel").mkdir(parents=True)
            (root / "proc" / "meminfo").write_text(
                "MemTotal:       131072000 kB\n", encoding="utf-8"
            )
            (root / "proc" / "sys" / "kernel" / "osrelease").write_text(
                "9.9.9-fixture\n", encoding="utf-8"
            )
            params = root / "sys" / "module" / "ttm" / "parameters"
            params.mkdir(parents=True)
            (params / "pages_limit").write_text("29360128\n", encoding="utf-8")
            (params / "page_pool_size").write_text("29360128\n", encoding="utf-8")
            gpu_params = root / "sys" / "module" / "amdgpu" / "parameters"
            gpu_params.mkdir(parents=True)
            (gpu_params / "gttsize").write_text("-1\n", encoding="utf-8")
            device = root / "sys" / "class" / "drm" / "card0" / "device"
            device.mkdir(parents=True)
            (device / "mem_info_gtt_total").write_text("120259084288\n", encoding="utf-8")
            (device / "mem_info_vram_total").write_text("1073741824\n", encoding="utf-8")
            (root / "sys" / "class" / "drm" / "card0-DP-1").mkdir()
            info = read_host(root)
            self.assertEqual(info["os"], "Fixture OS")
            self.assertEqual(info["kernel"], "9.9.9-fixture")
            self.assertEqual(info["ttm_pages_limit"], 29_360_128)
            self.assertEqual([gpu["name"] for gpu in info["gpus"]], ["card0"])
            report = format_report(info)
            self.assertIn("112 GiB", report)
            self.assertNotIn("card0-DP", report)
            self.assertIn("tokens/second", report)
            note = memory_note(info)
            self.assertIn("ttm.pages_limit=29360128", note)
            self.assertIn("card0 GTT 112 GiB", note)

    def test_missing_gpu_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            info = read_host(root)
            self.assertIsNone(info["mem_total_bytes"])
            self.assertEqual(info["gpus"], [])
            report = format_report(info)
            self.assertIn("not present", report)
            self.assertNotIn("8060S", report)
            self.assertNotIn("96", report)

    def test_live_cli_does_not_invent_speeds(self) -> None:
        result = run_script("show_memory.py", [])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("does not include tokens/second", result.stdout)
        self.assertNotIn("synthetic-fixture", result.stdout)


class LogbookTests(unittest.TestCase):
    def test_add_appends_and_refuses_bad_speed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bench.csv"
            row = build_row(
                model="=not-a-formula",
                quantization="Q4_K_M",
                context_tokens="4096",
                gen_tok_s="1.5",
                memory_note="VGM 96GB dedicated",
                notes="comma, stays in one cell",
                recorded_at="2026-12-06T00:00:00Z",
            )
            self.assertEqual(row["model"], "'=not-a-formula")
            append_rows(path, [row])
            append_rows(path, [build_row(model="second", prompt_tok_s="2", recorded_at="2026-12-06T00:00:01Z")])
            rows = load_rows(path)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["gen_tok_s"], "1.5")
            self.assertIn("comma, stays", rows[0]["notes"])
            with path.open(encoding="utf-8") as handle:
                raw = handle.read()
            self.assertIn('"comma, stays in one cell"', raw)
        with self.assertRaises(LogError):
            build_row(model="x", gen_tok_s="fast")
        with self.assertRaises(LogError):
            build_row(model="x", gen_tok_s="0")
        with self.assertRaises(LogError):
            build_row(model="", gen_tok_s="1")

    def test_schema_mismatch_does_not_append(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bench.csv"
            path.write_text("model,speed\nold,1\n", encoding="utf-8")
            before = path.read_text(encoding="utf-8")
            with self.assertRaises(LogError):
                append_rows(path, [build_row(model="x", gen_tok_s="1")])
            self.assertEqual(path.read_text(encoding="utf-8"), before)

    def test_import_llama_bench_and_block_synthetic_by_default(self) -> None:
        text = (FIXTURES / "llama_bench_synthetic.txt").read_text(encoding="utf-8")
        with self.assertRaises(LogError):
            parse_import(text, "auto", allow_synthetic=False)
        rows = parse_import(text, "auto", allow_synthetic=True)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["model"], "synthetic-fixture")
        self.assertEqual(rows[0]["prompt_tok_s"], "1.25")
        self.assertEqual(rows[0]["gen_tok_s"], "2.5")
        self.assertEqual(rows[0]["test"], "pp512+tg128")
        self.assertEqual(rows[0]["backend"], "Vulkan")
        self.assertEqual(rows[1]["model"], "synthetic-other")
        self.assertEqual(rows[1]["gen_tok_s"], "3.5")
        self.assertEqual(rows[1]["prompt_tok_s"], "")

    def test_import_ollama_needs_a_model_name(self) -> None:
        text = (FIXTURES / "ollama_verbose_synthetic.txt").read_text(encoding="utf-8")
        parsed = parse_import(text, "ollama", allow_synthetic=True)
        self.assertEqual(parsed[0]["prompt_tok_s"], "1.5")
        self.assertEqual(parsed[0]["gen_tok_s"], "2.25")
        with self.assertRaises(LogError):
            build_row(model=parsed[0]["model"], gen_tok_s=parsed[0]["gen_tok_s"])

    def test_cli_import_and_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "local.csv"
            blocked = run_script(
                "log_benchmark.py",
                ["import", "--file", str(FIXTURES / "llama_bench_synthetic.txt"), "--log", str(log)],
            )
            self.assertEqual(blocked.returncode, 2, blocked.stdout + blocked.stderr)
            self.assertFalse(log.exists())
            imported = run_script(
                "log_benchmark.py",
                [
                    "import",
                    "--file",
                    str(FIXTURES / "llama_bench_synthetic.txt"),
                    "--allow-synthetic",
                    "--log",
                    str(log),
                    "--quant",
                    "Q4_K_M",
                    "--context",
                    "512",
                    "--memory-note",
                    "fixture-only",
                    "--recorded-at",
                    "2026-12-06T03:04:05Z",
                ],
            )
            self.assertEqual(imported.returncode, 0, imported.stderr)
            with log.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["quantization"], "Q4_K_M")
            self.assertEqual(rows[0]["context_tokens"], "512")
            self.assertEqual(rows[0]["memory_note"], "fixture-only")
            self.assertNotEqual(rows[0]["gen_tok_s"], "")
            dry = run_script(
                "log_benchmark.py",
                [
                    "add",
                    "--model",
                    "dry-run-model",
                    "--gen-tok-s",
                    "1",
                    "--capture-host",
                    "--dry-run",
                    "--log",
                    str(log),
                    "--recorded-at",
                    "2026-12-06T03:04:06Z",
                ],
            )
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertIn("nothing written", dry.stdout)
            self.assertIn("MemTotal", dry.stdout)
            with log.open(newline="", encoding="utf-8") as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 2)

    def test_published_log_is_empty_and_matches_render(self) -> None:
        path = ROOT / "logs" / "benchmarks.csv"
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.splitlines(), [",".join(FIELDS)])
        rows = load_rows(path)
        self.assertEqual(rows, [])
        rendered = (ROOT / "logs" / "BENCHMARKS.md").read_text(encoding="utf-8")
        self.assertEqual(rendered, render_markdown(rows, "logs/benchmarks.csv"))
        self.assertIn("No measurements recorded.", rendered)
        self.assertNotIn("synthetic-fixture", rendered)


class ReadmeTests(unittest.TestCase):
    def test_readme_is_bilingual_and_does_not_claim_a_measurement(self) -> None:
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        for phrase in (
            "Strix Halo Local LLM Kit",
            "This repository does not include measurements from a Ryzen AI Max+ 395.",
            "2026-12-06",
            "Steven A.",
            "ttm.pages_limit",
            "gfx1151",
            "256 GB/s",
            "4–10",
            "llama.cpp",
            "LM Studio",
            "Ollama",
            "50 TOPS",
            "45–120",
            "96 GB",
            "112 GB",
            "Variable Graphics Memory",
            "统一内存",
            "可变显存",
            "本仓库没有在 Ryzen AI Max+ 395 上实测过。",
        ):
            self.assertIn(phrase, text, phrase)
        license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", license_text)
        self.assertIn("Steven A.", license_text)
        self.assertNotIn("Schaeffler", text)


if __name__ == "__main__":
    unittest.main()
