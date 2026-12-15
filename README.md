<div align="center">

# QNX Port Doctor

### Know what breaks before you port a Linux C/C++ project to QNX 8.0: every finding checked against your own SDP headers, and the build scaffolding written for you

[![Category: Developer Tooling & Host Tools](https://img.shields.io/badge/QNX_Global_Hackathon-Developer_Tooling_%26_Host_Tools-0C5F63)](https://qnx.devpost.com/)
[![Bonus: Best Codelab/Tutorial](https://img.shields.io/badge/Bonus-Best_Codelab%2FTutorial-0B6CB0)](codelab/port-a-linux-library-to-qnx.md)
[![QNX SDP 8.0](https://img.shields.io/badge/QNX_SDP-8.0-171C1E)](https://qnx.software/en/developers/get-started/qnx-everywhere)
[![tests](https://github.com/Madhavan20906/qnx-port-doctor/actions/workflows/tests.yml/badge.svg)](https://github.com/Madhavan20906/qnx-port-doctor/actions/workflows/tests.yml)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%E2%80%933.13-4D585C)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-4D585C)](LICENSE)

**[Demo video (2:27)](https://youtu.be/jN6l5D1VQEk)** · **[Codelab](codelab/port-a-linux-library-to-qnx.md)** · **[Verified on a real SDP](#verified-against-a-real-qnx-sdp-80)** · **[Install](#install-and-use)**

![HTML report for eclipse-mosquitto, verified against a real QNX SDP 8.0 on Windows: score 86, 20 findings checked against the SDP headers, epoll confirmed missing](docs/report-preview.png)

</div>

| | |
|---|---|
| **Category** | Developer Tooling & Host Tools |
| **Bonus prize** | Best Codelab/Tutorial: [Port a Linux library to QNX 8.0](codelab/port-a-linux-library-to-qnx.md) |
| **Runs on** | Windows or Linux with Python 3.8+ and no other dependencies (standard library only; macOS not yet tested). CI runs Windows and Linux on Python 3.8, 3.10, 3.12 and 3.13. |
| **Targets** | QNX SDP 8.0. `x86_64` is used end to end for a real port; `aarch64le` toolchains are generated but not hardware-tested. |
| **Toolchain it generates** | `qcc -Vgcc_ntox86_64` / `q++ -Vgcc_ntox86_64_cxx` (QNX SDP 8.0, GCC 12.2) via a CMake toolchain, meson cross file, autotools script or makefile fragment |
| **Proof it works with QNX** | [Live run against QNX SDP 8.0 on Windows](#verified-against-a-real-qnx-sdp-80), [a real port it drove to QNX 8.0](#it-drove-a-real-port), [video](https://youtu.be/jN6l5D1VQEk) |

---

## In one minute

The QNX open-source ports effort has hundreds of projects still to go, and every port starts the same way:
- grep for `epoll`;
- find the `<linux/*.h>` includes;
- discover that `-lrt` doesn't exist and that sockets need `-lsocket`;
- write a CMake toolchain from scratch;
- then find the rest one compile error at a time.

**QNX Port Doctor turns that first half-day into one command:**

```bash
qnx-port-doctor scan path/to/project --sdp "$QNX_TARGET" --generate --open
```

1. **Scans** C/C++ sources and build files against 43 QNX portability rules, with real understanding of `#if` guards, feature flags and vendored code.
2. **Verifies** every header and API question against **your installed QNX SDP 8.0 headers**, not a hard-coded list.
3. **Tells you the QNX-native fix** for each finding: `ionotify()` and pulses instead of epoll, `timer_create()` + `SIGEV_PULSE` instead of timerfd, run masks for affinity, and more.
4. **Scores the port** from 0 to 100, with an effort estimate.
5. **Writes the port scaffolding:** toolchain file, build scripts, and a compat header containing only the shims your project needs.
6. **Reports** as an interactive HTML page, Markdown, JSON and **SARIF**: findings land in VS Code's Problems panel or as GitHub code-scanning alerts, and `--fail-on` gates a pull request on QNX portability.

---

## Verified against a real QNX SDP 8.0

Run on Windows 11 with QNX SDP 8.0 installed (the full run is in the [video](https://youtu.be/jN6l5D1VQEk)):

```
> qnx-port-doctor scan mosquitto --sdp %QNX_TARGET%

qnx-port-doctor 0.1.0  ->  mosquitto
  754 files, 121322 lines, build system: cmake
  SDP: D:\QNX_SDP\target\qnx (20 findings checked against the real headers: 7 available, 13 missing; 7 re-graded)

  WARNING  epoll-call           x11   epoll call
           first: src/mux_epoll.c:51  if((db.epollfd = epoll_create(MAX_EVENTS)) == -1){
  WARNING  link-dl-pthread      x6    links libdl / libpthread
  WARNING  link-rt              x1    links librt
  WARNING  epoll                x1    epoll (Linux-only event API)
  INFO     platform-switch      x23   platform switch
  INFO     getrandom            x1    getrandom()
  ...
  errors 0  warnings 19  verify 0  info 38
  portability score 86/100  ->  small: a few targeted patches

  reports: report.html (open in a browser) | report.md | report.json | report.sarif
```

All 20 header and API questions were answered from the installed headers:

| mosquitto API | In QNX SDP 8.0? | What the report tells you |
|---|---|---|
| epoll (`epoll_create`, `epoll_ctl`, `epoll_wait`, `<sys/epoll.h>`, 12 uses) | **confirmed missing** | Keep `WITH_EPOLL` off for QNX, or move to `poll()` / `ionotify()` |
| `getrandom()` | **confirmed missing** | Keep `HAVE_GETRANDOM` off for QNX |
| `<malloc.h>`, `malloc_usable_size` and other glibc memory calls | **available** | This guarded path could be enabled on QNX; check the semantics match |

Missing APIs in guarded code are never raised to errors: the guard already keeps them out of the QNX build. Open the full interactive report from that run: [`docs/example-report-mosquitto.html`](docs/example-report-mosquitto.html) (download it and open it in a browser).

### What the real SDP taught the tool

Testing against a real Windows host and SDP, rather than only fixtures, found four bugs. All are fixed and each is now a regression test:

1. **Guarded code was skipped.** All of mosquitto's open questions sat inside feature blocks, so the first real run printed "0 re-graded". The SDP check now covers guarded code too, without ever raising guarded code to an error.
2. **Comments looked like declarations.** `epoll_create` appeared "available" because it occurs in an autoconf comment in the SDP's bundled `python3.13/pyconfig.h`, and in valgrind's copies of Linux syscall tables. The symbol index now ignores comments and string literals and skips valgrind's Linux tree.
3. **The same false positive for `getrandom`.** A `findstr` over the SDP proved it absent, and the fix above covers it.
4. **Python 3.12-only syntax** would have crashed the tool on Python 3.8–3.11. CI now runs Windows and Linux on Python 3.8–3.13.

---

## It drove a real port

**RTKLIB**, the open-source centimetre-level GNSS library, scored 94/100. The generated toolchain built it with `qcc` for QNX 8.0, and it now runs on the target: **32 of 34 checks pass** against Linux output, with the two differences proven to be numerical sensitivity rather than port bugs. The five patches are open upstream as [rtklibexplorer/RTKLIB#975](https://github.com/rtklibexplorer/RTKLIB/pull/975). The port is its own repository: [**rtklib-qnx**](https://github.com/Madhavan20906/rtklib-qnx).

The real `qcc` build hit one problem the scanner had missed: `rtkrcv/vt.c` defines `_POSIX_C_SOURCE 2`, and QNX's headers refuse `<pthread.h>` below POSIX.1b-1993. That is now rule `posix-c-source-too-low`, with a test, so the next port gets the warning before it compiles.

## Validation on real projects

Scans of widely used IoT, messaging and positioning projects (each under 2 s, without an SDP):

| Project | Files / lines | Errors | Warnings | Score | Notable findings |
|---|---|---|---|---|---|
| eclipse-mosquitto | 754 / 121k | 0 | 19 | 83 (86 with `--sdp`) | `<linux/in.h>` in `net_mosq.c`; epoll back-end behind `WITH_EPOLL`; `-lrt` / `-ldl` in Makefiles |
| zeromq/libzmq | 493 / 92k | 0 | 26 | 79 | epoll poller behind `ZMQ_IOTHREAD_POLLER_USE_EPOLL`; TIPC/VSOCK `<linux/*>` behind feature flags; CPU affinity |
| eclipse-paho/paho.mqtt.c | 115 / 68k | 2 | 3 | 92 | `/proc/version` read in `Log.c`; `-ldl` |
| rtklibexplorer/RTKLIB | 424 / 182k | 0 | 3 | 94 (96 with the QNX toolchain already generated, as in the video) | bare `pthread` link, missing `-lsocket`, `_POSIX_C_SOURCE 2` in `rtkrcv/vt.c`, `__APPLE__`/else serial switch without QNX |

---

## How it works

```mermaid
flowchart LR
    P["Linux C/C++ project<br/>sources, CMake, Makefiles,<br/>autotools, meson"] --> SC
    subgraph Tool["qnx-port-doctor (host, Python standard library only)"]
        SC["scanner.py<br/>comment/string stripping<br/>preprocessor stack<br/>guard and feature-flag detection<br/>platform-switch analysis"]
        R["rules.py<br/>43 rules, each with<br/>a QNX-native fix"]
        SDP["sdp.py<br/>index of the SDP's<br/>usr/include"]
        G["generate.py<br/>toolchain, build scripts,<br/>qnx_compat.h"]
        REP["report.py, html_report.py<br/>terminal, HTML, MD,<br/>JSON, SARIF"]
        AI["explain.py (optional)<br/>Ollama or Gemini,<br/>marked unverified"]
    end
    Q["QNX SDP 8.0<br/>$QNX_TARGET/usr/include"] --> SDP
    R --> SC --> SDP --> REP
    SC --> G
    AI -.-> REP
    G --> OUT1["qnx/ toolchain + scripts<br/>-> qcc build"]
    REP --> OUT2["report.html<br/>VS Code Problems (SARIF)<br/>GitHub code scanning"]
```

### Context, so it doesn't drown you in noise

- Comments and string literals are ignored (except for path rules such as `"/proc/cpuinfo"`).
- **Hits inside `#if __linux__` are downgraded**, because the project already has another path for other systems.
- **Self-guarded code** (`#ifdef CLOCK_BOOTTIME` around `CLOCK_BOOTTIME`) compiles out by itself and is reported as such.
- **Optional features** (`WITH_EPOLL`, `ZMQ_HAVE_TIPC`, `HAVE_GETRANDOM`) are reported as "turn this option off for QNX", not as hard errors.
- **Platform switches** (`#if __linux__ … #elif __APPLE__ … #endif`) that never mention `__QNX__` are flagged, with whether QNX falls into `#else` or into nothing at all.
- **Vendored trees** (`external/`, `third_party/`, `vendor/`, `deps/`) and other platforms' toolchain files are skipped by default.

### QNX-native fixes, not just warnings

| Linux construct | QNX 8.0 answer the report gives |
|---|---|
| `epoll` | `poll()` / `select()`, or `ionotify()` with a pulse on a channel and `MsgReceive()`; [qnx-ports/epoll](https://github.com/qnx-ports/epoll) as a compatibility option |
| `timerfd` | `timer_create()` + `SIGEV_PULSE` |
| CPU affinity (`sched_setaffinity`) | `ThreadCtl(_NTO_TCTL_RUNMASK)` |
| `memfd_create` | `shm_open(SHM_ANON)` |
| `/proc/self/exe`, `/proc/<pid>/status` | `/proc/self/exefile`, `devctl(DCMD_PROC_INFO)` |
| capabilities, `prctl` | `procmgr_ability()`, `pthread_setname_np` |
| `<endian.h>` / `<byteswap.h>` | `<gulliver.h>` |
| `-lrt`, `-ldl`, `-lpthread` | in libc on QNX: `Threads::Threads`, `${CMAKE_DL_LIBS}` |
| sockets without `-lsocket` | add `socket` to the link (generated toolchain does it) |
| `_POSIX_C_SOURCE` below 199309L | raise to `200112L` |

---

## Install and use

```bash
pip install git+https://github.com/Madhavan20906/qnx-port-doctor     # or: pip install -e .
qnx-port-doctor scan path/to/project                                 # quick look, no SDP needed
qnx-port-doctor scan path/to/project --sdp "$QNX_TARGET" --generate --open   # verified + scaffolding + HTML report
sh path/to/project/qnx/build-qnx.sh                                  # build for QNX 8.0 (after qnxsdp-env.sh)
qnx-port-doctor rules                                                # list all rules
```

**On Windows**, run `D:\QNX_SDP\qnxsdp-env.bat` (or your SDP path) first so `%QNX_TARGET%` is set, use `%QNX_TARGET%` in place of `$QNX_TARGET`, and build with `qnx\build-qnx.bat`.

| Option | Meaning |
|---|---|
| `--sdp DIR` | QNX target directory containing `usr/include` (defaults to `$QNX_TARGET`) |
| `--generate`, `--gen-dir` | write toolchain, build files and `qnx_compat.h` (default `<project>/qnx`) |
| `--arch x86_64\|aarch64le` | target architecture (`aarch64le` output is generated but not hardware-tested) |
| `--fail-on error\|warning\|verify` | non-zero exit code for CI gating |
| `--exclude DIR …`, `--vendored` | skip extra directories, or include vendored ones |
| `--explain ollama\|gemini`, `--model` | optional AI explanations (see below) |
| `--open` | open the HTML report in the browser |

**In CI:** [`examples/qnx-port-check.yml`](examples/qnx-port-check.yml) runs the scan on every pull request and uploads `report.sarif`, so QNX portability problems show up as GitHub code-scanning alerts on the changed lines.

**Optional AI explanations:** `--explain ollama` (a local model, offline) or `--explain gemini` (`$GEMINI_API_KEY`). The tool sends one request per rule, asking for a minimal `#if defined(__QNX__)` patch. The answer is clearly marked *unverified* in the report. The tool is complete without it; the deterministic rules and the SDP check are the source of truth.

---

## Codelab: port a Linux library to QNX 8.0

[**codelab/port-a-linux-library-to-qnx.md**](codelab/port-a-linux-library-to-qnx.md) takes about 75 minutes. It teaches a real port, RTKLIB, from scan to upstream pull request, written from the actual port including its mistakes:

1. Set up the environment
2. What "porting to QNX" really means
3. Scan before you compile
4. Try the build and let it fail
5. Patch 1: BLAS optional
6. Patch 2: link correctly
7. Patch 3: QNX serial bit rates
8. Patch 4: the POSIX level QNX's headers enforce
9. Prove it works on QNX, with the same answers as Linux
10. Fix what only the target can show you: a stack overflow, CRLF line endings, and how to tell a bug from numerical sensitivity
11. Package it for upstream

---

## How QNX Port Doctor answers the judging criteria

| Criterion | The short answer | Evidence |
|---|---|---|
| **Technological Implementation** | A preprocessor-aware scanner with 43 rules, an SDP header and symbol index, generators for four build systems, and five report formats including SARIF. It runs against a real QNX SDP 8.0 on Windows, with 14 tests in CI on two operating systems and four Python versions. | [How it works](#how-it-works), [real SDP run](#verified-against-a-real-qnx-sdp-80), [`tests/`](tests/) |
| **Design** | One command from repository to verified report and build scaffolding. An interactive report with a score, an effort scale, the files where the work is, and every finding next to its QNX fix. Works in CI and in VS Code. | [report screenshot](docs/report-preview.png), [example report](docs/example-report-mosquitto.html), [video](https://youtu.be/jN6l5D1VQEk) |
| **Potential Impact** | Every QNX port starts with the same discovery work. This tool makes it minutes instead of days, and its answers track the SDP you actually have. It already drove a real port with an upstream pull request. | [It drove a real port](#it-drove-a-real-port), [RTKLIB#975](https://github.com/rtklibexplorer/RTKLIB/pull/975) |
| **Innovation & AI Creativity** | Verification against real SDP headers instead of a fixed list, guard-aware triage, QNX-native fixes, and generated toolchains. Optional AI patches are offered but clearly marked unverified. | [Context handling](#context-so-it-doesnt-drown-you-in-noise), [`qnx_port_doctor/explain.py`](qnx_port_doctor/explain.py) |

## How it uses QNX (evidence for reviewers)

| What | Where |
|---|---|
| Indexes the installed QNX SDP 8.0 headers (`$QNX_TARGET/usr/include`), ignoring comments, string literals and valgrind's Linux headers, then re-grades findings | [`qnx_port_doctor/sdp.py`](qnx_port_doctor/sdp.py): `SDP` (L22), `SDP.header` (L33), `SDP.symbol` (L58), `resolve` (L76) |
| Generates QNX toolchains: `qcc -Vgcc_ntox86_64`, `q++ …_cxx`, `CMAKE_SYSTEM_NAME QNX`, sysroot, `-lsocket` | [`qnx_port_doctor/generate.py`](qnx_port_doctor/generate.py): `generate` (L127) |
| QNX compat shims: `ThreadCtl(_NTO_TCTL_RUNMASK)`, `shm_open(SHM_ANON)`, `pthread_setname_np`, `<gulliver.h>` | [`qnx_port_doctor/generate.py`](qnx_port_doctor/generate.py): `SHIMS` (L12) |
| QNX-native remediation for every rule (`ionotify`, pulses, `timer_create` + `SIGEV_PULSE`, `/proc/self/exefile`, `devctl(DCMD_PROC_*)`, `procmgr_ability`) | [`qnx_port_doctor/rules.py`](qnx_port_doctor/rules.py) |
| SARIF output for the QNX Toolkit for VS Code workflow (Problems panel) and GitHub code scanning | [`qnx_port_doctor/report.py`](qnx_port_doctor/report.py): `to_sarif` (L116) |
| Interactive HTML port survey | [`qnx_port_doctor/html_report.py`](qnx_port_doctor/html_report.py): `to_html` (L39) |
| A real QNX 8.0 port built with the generated toolchain and run on a QNX 8.0 target | [rtklib-qnx](https://github.com/Madhavan20906/rtklib-qnx) |

## Repository layout

```
qnx_port_doctor/scanner.py      source and build-file scanning, preprocessor and guard analysis
qnx_port_doctor/rules.py        43 rules with severity, QNX fix, QNX APIs and shim hints
qnx_port_doctor/sdp.py          QNX SDP header/symbol index and re-grading
qnx_port_doctor/generate.py     toolchains, build scripts, qnx_compat.h shims
qnx_port_doctor/report.py       terminal, Markdown, JSON, SARIF
qnx_port_doctor/html_report.py  interactive HTML report
qnx_port_doctor/explain.py      optional AI explanations (Ollama / Gemini)
qnx_port_doctor/cli.py          command-line interface
tests/                          14 tests with fixtures, run in CI
codelab/                        the codelab (Best Codelab/Tutorial entry)
examples/qnx-port-check.yml     GitHub Actions example with SARIF upload
docs/                           screenshots and an example report from a real SDP run
```

## Development

```bash
pip install -e . pytest && pytest -q        # 14 tests
```

## Limitations

- It is a heuristic scanner, not a compiler. Macro-generated calls and code paths selected only by the build system can be missed; the final word is always a `qcc` build, and the generated toolchain puts that one command away.
- The shims in `qnx_compat.h` are starting points (for example, affinity covers the calling thread and up to 32 CPUs) and are documented as such.
- `aarch64le` scaffolding is generated but has not been tested on hardware.

## Project history and credits

Created during the QNX Global Hackathon submission period (Nov 2 – Dec 15, 2026), solo, by Madhavan P. Python standard library only; no third-party runtime dependencies. Optional AI explanations call Ollama or the Google Gemini API only when the user asks for them.

## License

MIT, see [LICENSE](LICENSE).
