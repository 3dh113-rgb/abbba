# Strix Halo Local LLM Kit

[English](#english) · [简体中文](#zh-cn)

Personal toolkit for running local LLMs on a mini PC built around an **AMD Ryzen AI Max+ 395** (codename Strix Halo) with **128 GB** of unified memory. The git repository is named `abbba`. This title is the project name.

Written by Steven A. (GitHub: [3dh113-rgb](https://github.com/3dh113-rgb)). It is a set of notes and three small scripts. There is no company and no product behind it.

**This repository does not include measurements from a Ryzen AI Max+ 395.** Specs below are AMD's published figures. Speed ranges are public reports and back-of-the-envelope arithmetic. Document date: **2026-12-06**. The benchmark log ships with a header and no rows. Record your own machine; do not copy the ranges below into the log as if you had timed them.

<a id="english"></a>

## English

### Who it is for

You have, or you are setting up, a 128 GB Strix Halo box and you want a place to remember how the memory map works and how fast a given GGUF file actually was. The scripts run on any PC. The memory advice is for this chip.

A 24 GB or 32 GB discrete GPU is usually the faster machine for a model that already fits in its VRAM. This APU is the machine that can hold larger weights.

### The chip

AMD Ryzen AI Max+ 395, former codename Strix Halo. Figures in this table are from AMD's product page and the Ryzen AI Halo platform page, not from a teardown done for this repo.

| Item | Published figure |
| --- | --- |
| CPU | 16 Zen 5 cores / 32 threads, up to 5.1 GHz |
| GPU | Radeon 8060S, 40 RDNA 3.5 compute units, up to 2.9 GHz |
| NPU | XDNA 2, up to 50 TOPS |
| Memory | 256-bit LPDDR5X-8000, up to 128 GB, soldered |
| Bandwidth | 256 GB/s (8000 MT/s × 32 bytes) |
| TDP | 55 W default, configurable 45–120 W |

ROCm and llama.cpp call this iGPU **gfx1151**. That name is a compiler target, not a line on the consumer spec sheet. Ryzen AI 300 chips that are not "Max" (Strix Point, gfx1150) are a smaller GPU with a much smaller memory pool. This kit is not for those laptops.

LPDDR5X on this platform is soldered. Capacity is fixed when you buy the machine. A 32 GB or 64 GB Strix Halo box cannot use the 96 GB graphics setting described below. Check the capacity before you plan a 70B model.

AMD also quotes a higher combined CPU+GPU+NPU TOPS number. That number is not a token rate. llama.cpp, Ollama, and LM Studio generate tokens for large GGUF models on the Radeon 8060S (Vulkan or ROCm) or on the CPU. The ~50 TOPS NPU is for smaller runtimes aimed at that accelerator.

The chassis firmware picks a sustained power limit inside the 45–120 W range. A thin laptop and a 120 W mini PC are different machines. Write the limit you actually run into the log if you know it.

### What 128 GB changes

Weight sizes here are planning estimates (Q4_K_M is on the order of 0.6 bytes per parameter, Q8 a bit over 1, FP16 about 2). They are not a benchmark.

| Goal | 24 GB discrete | 32 GB discrete (a 5090 is this class) | 128 GB Strix Halo |
| --- | --- | --- | --- |
| Dense ~70B, Q4 weights near 40 GB | Does not fit | Does not fit | Weights fit, with room for some context |
| Dense ~70B, Q8 near 70–75 GB | Does not fit | Does not fit | Weights fit; a long context may not |
| Dense ~70B, FP16 near 140 GB | Does not fit | Does not fit | Does not fit |
| MoE whose file is 60–100 GB | Does not fit | Does not fit | Often fits |
| A 7B–32B model that already fits on the card | Usually much faster there | Usually much faster there | Runs, on a ~256 GB/s bus |

A discrete card can spill leftover layers into system RAM. That is a different, usually much slower, setup than keeping the model in its own VRAM.

Fitting is not the same thing as fast generation. A dense model reads on the order of its whole weight set for every new token. At AMD's 256 GB/s peak, 40 GB of weights is about 256 / 40 ≈ 6.4 tokens/s before KV traffic, runtime overhead, and the gap between peak and sustained bandwidth. Public write-ups through 2025–2026 often land dense ~70B generation in a rough **4–10 tok/s** band, with Q4 results commonly near 5 tok/s. MoE models are often faster, because each token reads the active experts rather than every weight. A 5090 is often much faster on models that fit in its VRAM: GDDR on that card is several times the bandwidth of this LPDDR bus.

Those speeds are other people's reports plus the arithmetic above. Replace them with a row from your own log.

KV cache sits on top of the weights and grows with context length. Quantizing it (q8_0 is a common llama.cpp choice) saves memory and can change answers. Compare a short sample before you trust it.

The memory is one pool. A browser and a desktop compositor spend RAM the model cannot use. Close heavy programs when a load is near the ceiling.

### Windows: Variable Graphics Memory

AMD's October 2025 guide describes the 128 GB Ryzen AI Max+ configuration as **up to 96 GB dedicated** graphics memory and **112 GB GPU-addressable**. The faster case is a workload that stays inside the 96 GB dedicated block. The rest of the addressable total is shared memory. Setting Variable Graphics Memory (VGM) is a BIOS-level reservation: that RAM stops being ordinary system RAM, and the CPU side drops by about the same amount (96 GB dedicated leaves on the order of 32 GB for Windows and CPU processes).

Menu names move. As of that AMD guide, on a consumer Ryzen AI Max+ system:

1. Install a current AMD Software: Adrenalin Edition. The guide required 25.8.1 WHQL or newer before the large VGM sizes worked. Use a current driver; do not pin that 2025 build forever.
2. Right-click the desktop, open AMD Software: Adrenalin Edition, then Performance → Tuning → Variable Graphics Memory.
3. On a 128 GB system, AMD's documented setting for large models is 96 GB. Apply it and restart.
4. Task Manager should then show a large dedicated GPU block and less system RAM.

Ryzen AI Max PRO machines are different. AMD's same guide says to set Dedicated Graphics Memory in the BIOS (the note names systems such as the HP Z2 Mini G1a) and to use AMD Software: PRO Edition.

This repository has not clicked through that UI. Write the value you actually applied into the log, for example `Adrenalin VGM 96GB dedicated`.

### Linux: GTT and ttm.pages_limit

On Linux the GPU reaches the same RAM through the GTT (graphics translation table). A large firmware carve-out stays reserved even when no model is loaded. Community write-ups for this platform usually set the BIOS UMA / dedicated framebuffer to the **smallest** option the board offers (often 512 MB or 1 GB), then raise the GTT ceiling in the kernel command line. The menu may be called UMA Frame Buffer Size, iGPU Memory, or Dedicated Graphics Memory. Some mini-PC firmwares hide it.

That small Linux carve-out and the Windows 96 GB VGM reservation are different settings. On a dual-boot disk, pick the one that matches the OS you are about to use.

The knobs:

- `ttm.pages_limit` counts 4 KiB pages. This is the ceiling current amdgpu asks for. The driver log says `amdgpu.gttsize` is deprecated in favor of this.
- `amdgpu.gttsize` is the older size in MiB. It is listed so older notes are recognizable.
- Neither one is a sysctl. On stock Ubuntu and Fedora kernels, amdgpu and ttm are often built-in, so a file under `/etc/modprobe.d` or `sysctl.d` may do nothing. Put the token on the kernel command line (GRUB or systemd-boot) and reboot.

The ceiling is not memory reserved at boot. The GPU grows into it when a model loads.

Arithmetic, not a tuned result. Recompute with `python3 scripts/gtt_pages.py` before you copy a number. Decimal `GB` is rejected on purpose: 112 GB (10^9 bytes) is not 112 GiB.

| Ceiling | `ttm.pages_limit` | `amdgpu.gttsize` (MiB, deprecated) |
| --- | ---: | ---: |
| 96 GiB | 25165824 | 98304 |
| 112 GiB | 29360128 | 114688 |
| 120 GiB | 31457280 | 122880 |

112 GiB is a common planning figure on a 128 GiB machine because it leaves the OS some RAM. It is not a result from this repo. Above 120 GiB, a GPU that actually used the whole ceiling would leave the OS very little. `scripts/gtt_pages.py 128GiB` prints that warning.

`config/linux-gtt-cmdline.example.txt` is the copy-paste note. It appends one token to the **existing** kernel command line. It does not set `ttm.page_pool_size`. Other guides sometimes set that pool equal to `pages_limit`; read the kernel docs before you add it. It also does not set `iommu=pt` or `amd_iommu=off`. Leave IOMMU at the distro default unless you have a reason you can explain.

Debian/Ubuntu: after editing `/etc/default/grub`, run `sudo update-grub` and reboot. Fedora/RHEL typically use `grub2-mkconfig`; the output path depends on the install. systemd-boot: add the same token to the loader entry's `options` line.

After reboot:

```bash
cat /sys/module/ttm/parameters/pages_limit
dmesg | grep -i "GTT memory ready"
python3 scripts/show_memory.py
```

If the machine does not boot, choose the previous boot entry, or edit the command line in the bootloader and drop the token you added.

### Software

Three front ends. Underneath, this kind of GGUF inference is llama.cpp or a fork of it.

- **llama.cpp** — <https://github.com/ggml-org/llama.cpp>. Vulkan uses the GPU driver you already have (Mesa RADV on Linux, Adrenalin on Windows). A source build that uses ROCm/HIP should target **gfx1151**. CMake option names change; follow the build docs for the revision you checked out. If you would rather not compile, use an upstream release binary marked Vulkan or ROCm, then confirm the log names the Radeon 8060S or gfx1151.
- **LM Studio** — <https://lmstudio.ai/>. Turn GPU offload up to the layers that fit, and turn on flash attention when that runtime offers it. On some versions the iGPU is listed and left disabled until you enable it. If a ROCm runtime is missing or crashes on load, use Vulkan. AMD's July 2025 LM Studio note is in Sources.
- **Ollama** — <https://ollama.com/>. After a model is loaded, `ollama ps` should show a GPU processor. On Windows this iGPU is typically reached through Vulkan. If the processor column is only CPU, fix that before you write down a speed.

Third-party containers, not maintained here: <https://github.com/kyuz0/amd-strix-halo-toolboxes>. Their README is the source for which image tag is current. Read it before you pull.

How to tell the model is on the GPU:

- llama.cpp names a Vulkan or ROCm device at startup.
- `ollama ps` mentions GPU in the processor column.
- LM Studio shows a GPU offload above zero layers.

If you only see the CPU, the number you time is a CPU number. Record it with `backend=CPU` if you keep it.

Prefer a native Windows or native Linux install for GPU inference. WSL2 support for this iGPU's large memory pool has come and gone across ROCm releases. Read the current AMD notes before spending time there.

This repo does not ship install logs. The installer's output is whatever your machine prints.

### Record your own run

The scripts do not launch a model.

```bash
python3 scripts/gtt_pages.py 112GiB
python3 scripts/show_memory.py
python3 scripts/log_benchmark.py add --help
python3 -m unittest tests/test_toolkit.py
```

Append one row. Replace `TOKENS_PER_SEC` with a number you measured. That word is a placeholder, not a result. The default file is `logs/local/benchmarks.csv`, which git ignores.

```bash
python3 scripts/log_benchmark.py add \
  --model "the-model-you-ran" \
  --quant Q4_K_M \
  --context 4096 \
  --gen-tok-s TOKENS_PER_SEC \
  --backend Vulkan \
  --memory-note "Adrenalin VGM 96GB dedicated" \
  --notes "power limit if you know it; flash attention; KV cache type"
```

Or save a llama-bench pipe table, or the text from `ollama run <model> --verbose`, and import it. `--capture-host` fills OS, kernel, and memory fields from files this machine exposes. It never fills tokens/second.

```bash
python3 scripts/log_benchmark.py import \
  --file bench.txt \
  --context 4096 \
  --memory-note "ttm.pages_limit=29360128" \
  --capture-host
```

`logs/benchmarks.csv` in git is the empty template (header only). `logs/BENCHMARKS.md` is a view of that empty file:

```bash
python3 scripts/log_benchmark.py render \
  --log logs/benchmarks.csv \
  --markdown logs/BENCHMARKS.md
```

`tests/fixtures/` is marked `SYNTHETIC PARSER FIXTURE`. The importer refuses those files unless you pass `--allow-synthetic`. Do not copy fixture numbers into a log.

On Windows, if `python3` is not on `PATH`, the same scripts run as `py -3 scripts\log_benchmark.py`.

What was run while writing this repository: the unit tests, `gtt_pages.py`, and `show_memory.py`, on a machine that is not a Ryzen AI Max+ 395. `show_memory.py` there reported no amdgpu device. That does not validate GTT behavior on Strix Halo.

### Sources

Accessed 2026-12-06.

- AMD Ryzen AI Max+ 395 product page (cores, Radeon 8060S, 256-bit LPDDR5X-8000, 128 GB, 55 W default, 45–120 W cTDP, NPU up to 50 TOPS): <https://www.amd.com/en/products/processors/laptop/ryzen/ai-300-series/amd-ryzen-ai-max-plus-395.html>
- 256 GB/s matches that bus (8000 MT/s × 32 bytes). AMD's Ryzen AI Halo platform page also lists 256 GB/s: <https://www.amd.com/en/products/processors/desktops/ryzen/ryzen-ai-halo/ryzen-ai-max-plus-395.html>
- 96 GB dedicated and 112 GB GPU-addressable, and the Adrenalin VGM clicks: <https://www.amd.com/en/blogs/2025/amd-ryzen-ai-max-personal-ai-supercomputing-guide.html>
- What VGM changes about CPU-visible RAM: <https://www.amd.com/en/blogs/2025/faqs-amd-variable-graphics-memory-vram-ai-model-sizes-quantization-mcp-more.html>
- AMD's July 2025 LM Studio note for the larger VGM sizes: <https://www.amd.com/en/blogs/2025/amd-ryzen-ai-max-upgraded-run-up-to-128-billion-parameter-llms-lm-studio.html>
- llama.cpp: <https://github.com/ggml-org/llama.cpp>

License: [MIT](LICENSE). Notes for later, including a blank "how I use this" section: [CONTRIBUTING.md](CONTRIBUTING.md).

<a id="zh-cn"></a>

## 简体中文

个人工具包，用来在 **AMD Ryzen AI Max+ 395**（代号 Strix Halo）、**128 GB** 统一内存的小主机上跑本地 LLM。Git 仓库名是 `abbba`，文档标题用上面的英文项目名。

作者 Steven A.（GitHub：[3dh113-rgb](https://github.com/3dh113-rgb)）。这里是笔记和三个小脚本，没有公司，也没有产品。

**本仓库没有在 Ryzen AI Max+ 395 上实测过。** 规格来自 AMD 公开数据。速度范围来自公开报道和一道估算。文档日期：**2026-12-06**。基准日志只有表头，没有数据行。把下面的范围抄进日志，并不能变成你的实测。

### 适合谁

你已经有、或者正在配置一台 128 GB 的 Strix Halo，想记住内存怎么划、某个 GGUF 实际有多快。脚本在普通电脑上就能跑。内存方面的建议是针对这颗芯片的。

模型如果已经放得进 24 GB 或 32 GB 独立显卡，那张卡通常更快。这颗 APU 的用处是装下更大的权重。

### 这颗芯片

AMD Ryzen AI Max+ 395，原代号 Strix Halo。表里的数字来自 AMD 产品页和 Ryzen AI Halo 平台页，不是本仓库拆机测的。

| 项目 | 公开数字 |
| --- | --- |
| CPU | 16 个 Zen 5 核心 / 32 线程，最高 5.1 GHz |
| GPU | Radeon 8060S，40 个 RDNA 3.5 计算单元，最高 2.9 GHz |
| NPU | XDNA 2，最高 50 TOPS |
| 内存 | 256-bit LPDDR5X-8000，最高 128 GB，焊在板上 |
| 带宽 | 256 GB/s（8000 MT/s × 32 字节） |
| TDP | 默认 55 W，可配置 45–120 W |

ROCm 和 llama.cpp 把这块核显叫做 **gfx1151**。这是编译目标的名字，不是消费级规格表上的一行。名字里不带 Max 的 Ryzen AI 300（Strix Point，gfx1150）是更小的核显，内存池也小得多。这份工具包不面向那些笔记本。

这个平台上的 LPDDR5X 是焊死的，买的时候容量就定了，不能再加内存条。32 GB 或 64 GB 的 Strix Halo 用不了下面说的 96 GB 显存档。规划 70B 之前先确认容量。

AMD 还会报一个把 CPU、GPU、NPU 加在一起的更高 TOPS。那个数字不是 token 速度。llama.cpp、Ollama、LM Studio 跑大型 GGUF 时，走 Radeon 8060S（Vulkan 或 ROCm）或者 CPU。大约 50 TOPS 的 NPU 留给面向这块加速器的小型运行时。

机箱固件在 45–120 W 里选定一个持续功耗。轻薄本和 120 W 小主机不是同一台机器。知道功耗墙的话，写进日志。

### 128 GB 改变了什么

这里的体积是规划估算（Q4_K_M 大约每个参数 0.6 字节，Q8 略高于 1 字节，FP16 大约 2 字节），不是跑分。

| 目标 | 24 GB 独显 | 32 GB 独显（5090 属于这一档） | 128 GB Strix Halo |
| --- | --- | --- | --- |
| 稠密约 70B，Q4 权重约 40 GB | 放不下 | 放不下 | 权重放得下，还能留一点上下文 |
| 稠密约 70B，Q8 约 70–75 GB | 放不下 | 放不下 | 权重放得下；很长的上下文未必 |
| 稠密约 70B，FP16 约 140 GB | 放不下 | 放不下 | 放不下 |
| 文件 60–100 GB 的 MoE | 放不下 | 放不下 | 常常放得下 |
| 已经放得进独显的 7B–32B | 通常在独显上快得多 | 通常在独显上快得多 | 能跑，总线大约 256 GB/s |

独显可以把放不下的层丢到系统内存。那是另一种跑法，通常比整模留在显存里慢得多。

放得下不等于生成快。稠密模型每生成一个新 token，大约要把全部权重读一遍。按 AMD 的 256 GB/s 峰值，40 GB 权重大约是 256 / 40 ≈ 6.4 token/s，这还没算 KV、运行时开销，以及实际带宽到不了峰值。2025–2026 的公开记录里，稠密约 70B 的生成速度常常落在大约 **4–10 tok/s** 这个粗范围，Q4 往往在 5 token/s 附近。MoE 往往更快，因为每个 token 主要读被激活的专家，而不是每一份权重。5090 在放得进它显存的模型上往往快得多：那张卡的 GDDR 带宽是这条 LPDDR 总线的数倍。

这些速度是别人的报道加上上面的算术，不是本仓库测的。用你自己的日志替换它们。

KV cache 在权重之外，随上下文变长。把它量化（llama.cpp 里常见 q8_0）能省内存，也可能改变回答。先拿一小段话对比。

内存是同一池。浏览器和桌面也会占 RAM。模型接近上限时，先关掉重的程序。

### Windows：可变显存（VGM）

AMD 2025 年 10 月的说明把 128 GB 的 Ryzen AI Max+ 写成：**最高 96 GB 专用**显存，**GPU 可寻址 112 GB**。更快的情况是工作负载留在那 96 GB 专用块里。多出来的可寻址部分是共享内存。可变显存（Variable Graphics Memory，VGM）是 BIOS 级划拨：划出去的 RAM 不再是普通系统内存，CPU 侧大约少掉同样一块（96 GB 专用之后，留给 Windows 和 CPU 进程的大约是 32 GB 这一量级）。

菜单会变。按那份 AMD 说明，消费级 Ryzen AI Max+ 大致是：

1. 安装当前的 AMD Software: Adrenalin Edition。那份说明要求 25.8.1 WHQL 或更新，更大的 VGM 才可用。用当前驱动，不必永远停在 2025 年那个版本。
2. 桌面右键，打开 AMD Software: Adrenalin Edition，然后 Performance → Tuning → Variable Graphics Memory。
3. 在 128 GB 的机器上，AMD 为大型模型写的档位是 96 GB。应用后重启。
4. 任务管理器里应能看到一大块专用 GPU 内存，系统内存相应变少。

Ryzen AI Max PRO 不同。同一份说明要求在 BIOS 里设 Dedicated Graphics Memory（文中点了 HP Z2 Mini G1a 这一类机器），驱动用 AMD Software: PRO Edition。

本仓库没有在 Windows 上点过这个界面。把你实际设的值写进日志，例如 `Adrenalin VGM 96GB dedicated`。

### Linux：GTT 与 ttm.pages_limit

在 Linux 上，GPU 通过 GTT（图形转换表）使用同一块内存。固件里划出去的大块会一直占着，即使没有模型在跑。针对这个平台的社区文章通常把 BIOS 里的 UMA / 专用帧缓冲设成主板允许的**最小值**（常见 512 MB 或 1 GB），再在内核命令行上提高 GTT 上限。菜单可能叫 UMA Frame Buffer Size、iGPU Memory 或 Dedicated Graphics Memory。有的小主机固件不提供这一项。

Linux 上的小预留，和 Windows 上 96 GB 的 VGM 划拨，是两件不同的事。双系统时，按你即将进入的系统来设。

参数：

- `ttm.pages_limit` 是 4 KiB 页的个数。这是当前 amdgpu 要求使用的上限。驱动日志会说 `amdgpu.gttsize` 已弃用，请改用这个。
- `amdgpu.gttsize` 是旧参数，单位 MiB。列出来是为了认得旧笔记。
- 两个都不是 sysctl。Ubuntu 和 Fedora 的常见内核里，amdgpu 和 ttm 往往是内建的，写在 `/etc/modprobe.d` 或 `sysctl.d` 里可能完全无效。把参数放到内核命令行（GRUB 或 systemd-boot），然后重启。

这个上限不是开机就划走的内存。模型加载时，GPU 才会往里增长。

下面是算术，不是调优结果。复制之前用 `python3 scripts/gtt_pages.py` 重算。工具会拒绝十进制的 `GB`：112 GB（10^9 字节）不是 112 GiB。

| 上限 | `ttm.pages_limit` | `amdgpu.gttsize`（MiB，已弃用） |
| --- | ---: | ---: |
| 96 GiB | 25165824 | 98304 |
| 112 GiB | 29360128 | 114688 |
| 120 GiB | 31457280 | 122880 |

112 GiB 是 128 GiB 机器上常见的规划数字，给系统留一点 RAM。它不是本仓库的实测最佳值。超过 120 GiB 时，如果 GPU 真的用满上限，系统就几乎没内存了。`scripts/gtt_pages.py 128GiB` 会打印这条提醒。

可复制的说明在 `config/linux-gtt-cmdline.example.txt`。它是在**现有**内核命令行后面加一个参数。它不设置 `ttm.page_pool_size`。别的指南有时把这个池设成和 `pages_limit` 一样大；加之前先读内核文档。它也不设置 `iommu=pt` 或 `amd_iommu=off`。没有说得清的理由，就保持发行版的 IOMMU 默认值。

Debian/Ubuntu：改完 `/etc/default/grub` 后执行 `sudo update-grub`，再重启。Fedora/RHEL 通常用 `grub2-mkconfig`，输出路径视安装而定。systemd-boot：把同一个参数加到启动条目的 `options` 行。

重启后核对：

```bash
cat /sys/module/ttm/parameters/pages_limit
dmesg | grep -i "GTT memory ready"
python3 scripts/show_memory.py
```

如果开不了机，选上一条启动项，或者在启动菜单里临时删掉你加的参数。

### 软件

三个入口。这类 GGUF 推理底下大多是 llama.cpp 或它的分支。

- **llama.cpp** — <https://github.com/ggml-org/llama.cpp>。Vulkan 用你已经装好的 GPU 驱动（Linux 上常见 Mesa RADV，Windows 上是 Adrenalin）。源码构建若走 ROCm/HIP，GPU 目标是 **gfx1151**。CMake 选项的名字会变，以你检出的那个版本的编译说明为准。不想自己编译，就用上游发布里标了 Vulkan 或 ROCm 的二进制，然后确认日志里出现 Radeon 8060S 或 gfx1151。
- **LM Studio** — <https://lmstudio.ai/>。把 GPU offload 开到放得下的层数，该运行时如果提供 Flash Attention 就打开。有的版本里核显在列表中但默认禁用，需要你打开。ROCm 运行时如果没有，或者一加载就崩溃，就用 Vulkan。AMD 2025 年 7 月关于 LM Studio 的说明见来源。
- **Ollama** — <https://ollama.com/>。模型加载后，`ollama ps` 的处理器列应该是 GPU。在 Windows 上，这块核显通常经 Vulkan 使用。如果处理器列只有 CPU，先解决这个，再记录速度。

第三方容器，不是本仓库维护的：<https://github.com/kyuz0/amd-strix-halo-toolboxes>。当前镜像标签以他们的 README 为准。拉取之前自己读一遍。

怎样确认模型在 GPU 上：

- llama.cpp 启动时点名了 Vulkan 或 ROCm 设备。
- `ollama ps` 的处理器列提到 GPU。
- LM Studio 里 GPU offload 的层数大于 0。

如果只看到 CPU，你测到的就是 CPU 速度。要留的话，`backend` 填 CPU。

GPU 推理放在原生 Windows 或原生 Linux 上。WSL2 对这块核显大内存的支持，随 ROCm 版本时有时无。花时间之前先看 AMD 当前的说明。

本仓库不附带安装日志。安装程序印出什么，以你的机器为准。

### 记下你自己的结果

脚本不会启动模型。

```bash
python3 scripts/gtt_pages.py 112GiB
python3 scripts/show_memory.py
python3 scripts/log_benchmark.py add --help
python3 -m unittest tests/test_toolkit.py
```

追加一行时，把 `TOKENS_PER_SEC` 换成你测到的数字。这个词是占位符，不是结果。默认写到 `logs/local/benchmarks.csv`，该路径已被 git 忽略。

```bash
python3 scripts/log_benchmark.py add \
  --model "the-model-you-ran" \
  --quant Q4_K_M \
  --context 4096 \
  --gen-tok-s TOKENS_PER_SEC \
  --backend Vulkan \
  --memory-note "Adrenalin VGM 96GB dedicated" \
  --notes "功耗墙（如果知道）；flash attention；KV cache 类型"
```

也可以保存 llama-bench 的默认表格，或 `ollama run <model> --verbose` 的文本，再导入。`--capture-host` 只填写这台机器文件里读得到的操作系统、内核和内存信息，不会填写 token/s。

```bash
python3 scripts/log_benchmark.py import \
  --file bench.txt \
  --context 4096 \
  --memory-note "ttm.pages_limit=29360128" \
  --capture-host
```

仓库里的 `logs/benchmarks.csv` 是空模板（只有表头）。`logs/BENCHMARKS.md` 是这张空表的视图：

```bash
python3 scripts/log_benchmark.py render \
  --log logs/benchmarks.csv \
  --markdown logs/BENCHMARKS.md
```

`tests/fixtures/` 标了 `SYNTHETIC PARSER FIXTURE`。除非加上 `--allow-synthetic`，导入器会拒绝这些文件。不要把夹具里的数字抄进日志。

在 Windows 上如果没有 `python3` 命令，用 `py -3 scripts\log_benchmark.py` 跑同样的脚本。

写这份仓库时实际跑过的是单元测试、`gtt_pages.py` 和 `show_memory.py`，跑在一台不是 Ryzen AI Max+ 395 的机器上。当时 `show_memory.py` 报告没有 amdgpu 设备。这不能说明 Strix Halo 上的 GTT 行为。

### 来源

访问日期 2026-12-06。

- AMD Ryzen AI Max+ 395 产品页（核心数、Radeon 8060S、256-bit LPDDR5X-8000、128 GB、默认 55 W、cTDP 45–120 W、NPU 最高 50 TOPS）：<https://www.amd.com/en/products/processors/laptop/ryzen/ai-300-series/amd-ryzen-ai-max-plus-395.html>
- 256 GB/s 与这条总线一致（8000 MT/s × 32 字节）。AMD Ryzen AI Halo 平台页也写了 256 GB/s：<https://www.amd.com/en/products/processors/desktops/ryzen/ryzen-ai-halo/ryzen-ai-max-plus-395.html>
- 96 GB 专用、112 GB GPU 可寻址，以及 Adrenalin 里 VGM 的点击路径：<https://www.amd.com/en/blogs/2025/amd-ryzen-ai-max-personal-ai-supercomputing-guide.html>
- VGM 会怎样改变 CPU 可见内存：<https://www.amd.com/en/blogs/2025/faqs-amd-variable-graphics-memory-vram-ai-model-sizes-quantization-mcp-more.html>
- AMD 2025 年 7 月关于更大 VGM 与 LM Studio 的说明：<https://www.amd.com/en/blogs/2025/amd-ryzen-ai-max-upgraded-run-up-to-128-billion-parameter-llms-lm-studio.html>
- llama.cpp：<https://github.com/ggml-org/llama.cpp>

许可：[MIT](LICENSE)。以后要补的笔记，包括空白的「我怎么用」： [CONTRIBUTING.md](CONTRIBUTING.md)。
