# Contributing

This is a personal toolkit published by Steven A. (GitHub: [3dh113-rgb](https://github.com/3dh113-rgb)). Small corrections are welcome. The useful kind of change is a fix to a command, a clearer warning, or a row you measured on hardware you have.

## How I use this

Owner notes. Fill these in after you have actually run models on your own machine. Nothing is filled in yet.

- Machine:
- OS, and the driver or kernel you boot:
- VGM or GTT setting you settled on:
- Runtimes you actually use:
- Models you keep locally:

## What belongs here

- Fixes to the scripts, with a test that fails before the fix.
- Corrections to the README when AMD or the upstream tools change a menu, a flag, or a supported GPU target. Keep the date, and keep vendor numbers attributed to the vendor.
- Your own benchmark rows, if you want them in git, produced by `scripts/log_benchmark.py` from output you saved. Say which machine and which OS in the row.

## What does not belong here

- Token rates copied from someone else's post, presented as results from this repository.
- Screenshots or logs of inference you do not have.
- Private data: email addresses, phone numbers, street addresses, account names from work, employer documents.
- A rewritten history full of empty commits.

## Checks

From the repository root:

```bash
python3 -m unittest tests/test_toolkit.py
python3 scripts/gtt_pages.py 112GiB
python3 scripts/show_memory.py
```

`show_memory.py` prints whatever this computer exposes. On a machine without the amdgpu driver it should say that amdgpu sysfs is absent. That message is correct.
