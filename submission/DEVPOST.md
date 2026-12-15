# Devpost submission: qnx-port-doctor

> Paste each section into the matching Devpost field. Replace **[FILL]**. Reword anything that doesn't sound like you.

**Category:** Developer Tooling & Host Tools
**Bonus prize:** Best Codelab / Tutorial. Codelab URL: https://github.com/Madhavan20906/qnx-port-doctor/blob/main/codelab/port-a-linux-library-to-qnx.md
**Repo:** https://github.com/Madhavan20906/qnx-port-doctor
**Video:** https://youtu.be/jN6l5D1VQEk

---

## Tagline
One command tells you what blocks a Linux C/C++ project from building on QNX 8.0, checked against your real SDP headers, and generates the toolchain to start the port.

## Inspiration
QNX's open-source ports dashboard has hundreds of ported packages and many more to go. Every port starts with the same half-day of archaeology: grep for epoll, find the `<linux/*.h>` includes, discover `-lrt` doesn't exist and sockets need `-lsocket`, and write a CMake toolchain from scratch. I wanted that half-day to be one command, with verdicts I could trust.

## What it does
- **Scans** C/C++ sources and build files (CMake, Make, autotools, meson) with 40+ rules: epoll, inotify/eventfd/timerfd/signalfd, `<linux/*>` UAPI headers, prctl, CPU affinity, memfd, mremap, Linux-only clocks, raw `syscall()`, Linux `/proc` files, glibc extensions, `-lrt/-ldl/-lpthread`, missing `-lsocket`, and CMake/autotools branches that assume UNIX means Linux.
- **Understands context:** it ignores comments and strings. It downgrades hits inside `#if __linux__` (an alternative path exists), self-guarded code (`#ifdef CLOCK_BOOTTIME`) and optional features (`WITH_EPOLL` → "turn this off for QNX"). It flags `#if __linux__ … #elif __APPLE__` chains that forget `__QNX__`, and skips vendored code.
- **Verifies against your installed QNX SDP** (`--sdp $QNX_TARGET`): "verify" findings are re-graded against the real QNX 8.0 headers on disk, either *available, check semantics* or *confirmed missing*. Verdicts follow your SDP, not the tool's guess.
- **Gives a QNX-native fix** for each rule: `ionotify()` + pulses, `timer_create()` + `SIGEV_PULSE`, `ThreadCtl(_NTO_TCTL_RUNMASK)`, `shm_open(SHM_ANON)`, `/proc/self/exefile`, `devctl(DCMD_PROC_INFO)`, `procmgr_ability()`, `<gulliver.h>`.
- **Generates the port scaffolding:** a CMake toolchain (or meson cross file / autotools script / make include), build scripts for Windows and Linux, and a `qnx_compat.h` with only the shims the project needs (renamed + macro-mapped so they never clash with the SDP).
- **An interactive HTML port survey** (`--open`): which files hold the port work, severity filters, search, and each hit in its source context next to the QNX fix.
- **Reports** in the terminal, Markdown, JSON and **SARIF**: findings show up in VS Code's Problems panel next to the QNX Toolkit, or as GitHub code-scanning alerts in CI (`--fail-on error`).
- Optional AI explanations (local Ollama or Gemini), clearly labelled unverified. The tool works fully without them.

## How I built it
Pure Python, no dependencies (runs anywhere the QNX SDP runs). A light C lexer strips comments and strings while keeping line numbers; a preprocessor stack tracks `#if` context; rules are data (`rules.py`); the SDP resolver indexes every identifier in `$QNX_TARGET/usr/include` once per run. 11 unit tests, plus CI.

## Validation on real projects
| Project | Files / lines | Errors | Warnings | Score |
|---|---|---|---|---|
| eclipse-mosquitto | 754 / 121k | 0 | 19 | 83 |
| zeromq/libzmq | 493 / 92k | 0 | 26 | 79 |
| eclipse-paho/paho.mqtt.c | 115 / 68k | 2 | 3 | 92 |
| rtklibexplorer/RTKLIB | 300+ files | 0 | 3 | 94 |

All scans take under 2 s. Testing on real repos surfaced six false-positive patterns, which I fixed (e.g. `SYS_TREE_QOS` matched as a syscall number; vendored Windows `wepoll` reported as epoll).

**It found a real issue:** paho.mqtt.c claims QNX support, but its trace header reads `/proc/version`, which doesn't exist as a text file on QNX, so the OS version was silently missing. I wrote a fix (a `uname()` fallback); it has not been submitted upstream yet.

**It drove a real port:** RTKLIB, centimeter-level GNSS positioning, ported to QNX 8.0 with this tool ([rtklib-qnx](https://github.com/Madhavan20906/rtklib-qnx), separate entry). The fixes are open upstream as [RTKLIB#975](https://github.com/rtklibexplorer/RTKLIB/pull/975). The real `qcc` build then hit one problem the scanner had missed: `rtkrcv/vt.c` defines `_POSIX_C_SOURCE 2`, and QNX's headers refuse `<pthread.h>` below POSIX.1b-1993. I turned it into a new rule (`posix-c-source-too-low`, with a test), so the next port gets the warning before compiling. The port also hit a runtime-only bug (unit tests overflowing QNX's smaller main-thread stack), which a static scanner can't see; the codelab teaches how to catch it.

**SDP verification run (Windows, real QNX SDP 8.0 headers):** mosquitto, `--sdp %QNX_TARGET%`: *20 findings checked against the real headers: 7 available, 13 missing*. Confirmed missing: epoll (12 references, behind `WITH_EPOLL`) and `getrandom()` (behind `HAVE_GETRANDOM`, so keep it off). Available: `<malloc.h>` and the glibc memory functions. Result: 0 errors, 0 open questions, score 86/100.

## Challenges
False positives. A naive grep is useless on real projects: the first scans of libzmq and mosquitto were noisy. Context tracking (Linux guards, self-guards, feature flags, vendored dirs, Windows-only switches) is what made the output trustworthy.

The real QNX SDP 8.0 on Windows found three more problems that my Linux tests could not:
- **Guarded findings were skipped.** All 7 of mosquitto's open questions sat inside feature blocks, so the first real run printed "0 re-graded". The SDP check now covers guarded code too, without ever raising guarded code to an error.
- **Comments looked like declarations.** `epoll_create` and `getrandom` appeared "available" because they occur in comments of bundled third-party headers (`python3.13/pyconfig.h`) and in valgrind's copies of Linux headers. I proved it with `findstr` on the SDP. The index now ignores comments, string literals and valgrind's Linux tree. Each case is now a regression test.
- **Two Python 3.12-only f-strings** would have crashed the tool on Python 3.8–3.11. CI now runs Windows and Linux on Python 3.8–3.13.

## What I learned
How QNX differs from Linux in practice: libsocket, run masks, `/proc` as a devctl filesystem, `SHM_ANON`, QNX termios. Also that most "portable POSIX" projects are portable to Linux and macOS, not to POSIX.

## What's next
More rules from the qnx-ports patch history, auto-applied fixes for safe cases, a VS Code extension wrapper, and integration with the qnx-ports build-files layout.

## Evidence of QNX use (for reviewers)
| What | Where |
|---|---|
| Re-grades findings against the installed QNX SDP 8.0 headers | `qnx_port_doctor/sdp.py`: `SDP.header`, `SDP.symbol`, `resolve` |
| Generates QNX toolchains (`qcc`/`q++`, `CMAKE_SYSTEM_NAME QNX`, sysroot, `-lsocket`) | `qnx_port_doctor/generate.py`: `generate` |
| QNX compat shims (`ThreadCtl` run masks, `SHM_ANON`, `pthread_setname_np`, `<gulliver.h>`) | `generate.py`: `SHIMS` |
| QNX-native remediation per rule | `qnx_port_doctor/rules.py` |
| SARIF for the VS Code / QNX Toolkit workflow | `qnx_port_doctor/report.py`: `to_sarif` |

## Built with
python, qnx, cmake, sarif, github-actions

## Build and run
Host tool (any OS with Python ≥ 3.8; CI on Windows and Linux, Python 3.8–3.13). Targets QNX SDP 8.0: x86_64 used end to end for the RTKLIB port; aarch64le toolchain generated but not hardware-tested. `pip install -e .` then `qnx-port-doctor scan <project> --sdp %QNX_TARGET% --generate`.
