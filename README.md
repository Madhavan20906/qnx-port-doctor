# qnx-port-doctor

**Find what stops a Linux C/C++ project from building on QNX 8.0, check every finding against your installed QNX SDP, and generate the build scaffolding to start the port.**

**Category:** Developer Tooling & Host Tools · **Runs on:** any host with Python ≥ 3.8 and no other dependencies (CI: Windows and Linux, Python 3.8–3.13) · **Targets:** QNX SDP 8.0 `x86_64` (used end to end for a real port) and `aarch64le` (toolchain generated, not hardware-tested)

The QNX open-source ports effort has hundreds of projects to go. Every port starts the same way: grep for `epoll`, find the `<linux/*.h>` includes, discover that `-lrt` doesn't exist, learn that sockets need `-lsocket`, write a CMake toolchain from scratch. qnx-port-doctor turns that first half-day into one command. Its answers are checked against the real SDP headers, not a hard-coded list.

![HTML report for eclipse-mosquitto, verified against a real QNX SDP 8.0 on Windows: 20 findings checked, epoll confirmed missing](docs/report-preview.png)

Open the full interactive report from that run: [`docs/example-report-mosquitto.html`](docs/example-report-mosquitto.html) (download it and open it in a browser).

## Demo

`<YouTube link>`

```
$ qnx-port-doctor scan mosquitto --sdp $QNX_TARGET --generate

qnx-port-doctor 0.1.0  ->  mosquitto
  754 files, 121322 lines, build system: cmake

  WARNING  epoll-call           x11   epoll call
           first: src/mux_epoll.c:51  if((db.epollfd = epoll_create(MAX_EVENTS)) == -1){
  WARNING  link-rt              x1    links librt
           first: apps/db_dump/Makefile:36  LIBS:=$(LIBS) -lrt
  VERIFY   getrandom            x1    getrandom()
  INFO     platform-switch      x34   platform switch
  ...
  errors 0  warnings 19  verify 7  info 31
  portability score 83/100  ->  small: a few targeted patches
  generated: qnx/qnx-x86_64.cmake, qnx/build-qnx.sh, qnx/build-qnx.bat, qnx/qnx_compat.h
```

## What it does

1. **Scans** C/C++ sources and build files (CMake, Makefiles, autotools, meson) against 40+ rules: epoll, inotify/eventfd/timerfd/signalfd, `<linux/*>` UAPI headers, `prctl`, CPU affinity, `memfd_create`, `mremap`, Linux-only clock ids, raw `syscall()`, Linux `/proc` text files, glibc extensions, `-lrt`/`-ldl`/`-lpthread`, missing `-lsocket`, and CMake/autotools branches that assume UNIX means Linux.
2. **Understands context**, so it doesn't drown you in noise:
   - comments and string literals are ignored (except for path rules such as `"/proc/cpuinfo"`);
   - hits inside `#if __linux__` are downgraded: the project already has another path;
   - self-guarded code (`#ifdef CLOCK_BOOTTIME` around `CLOCK_BOOTTIME`) compiles out by itself;
   - code inside optional features (`WITH_EPOLL`, `ZMQ_HAVE_TIPC`, `HAVE_GETRANDOM`) is reported as "turn this option off for QNX", not as a hard error;
   - platform switches (`#if __linux__ … #elif __APPLE__ … #endif`) that never mention `__QNX__` are flagged, with whether QNX falls into `#else` or into nothing;
   - vendored trees (`external/`, `third_party/`, `vendor/`, `deps/`) and other platforms' toolchain files are skipped by default.
3. **Verifies against your SDP** (`--sdp $QNX_TARGET`). Header and symbol rules are re-graded against the actual QNX 8.0 headers on disk: present → *"available, verify semantics"*; absent → *"confirmed missing"*. The verdict tracks your SDP version, not the tool's guess. Findings inside a guard (a Linux-only `#if`, a self-guard, or an optional feature block such as `HAVE_GETRANDOM`) are checked as well: the answer tells you whether that path could be switched on for QNX. A missing API in guarded code is never raised to an error, because the guard already keeps it out of the QNX build.
4. **Gives a QNX-native fix** for each rule: `ionotify()` + pulses instead of epoll, `timer_create()` + `SIGEV_PULSE` instead of timerfd, `ThreadCtl(_NTO_TCTL_RUNMASK)` for affinity, `shm_open(SHM_ANON)` for memfd, `/proc/self/exefile`, `devctl(DCMD_PROC_INFO)`, `procmgr_ability()`, `<gulliver.h>`.
5. **Generates the port scaffolding** (`--generate`, written to `<project>/qnx/` so it can be committed with the port):
   - CMake toolchain `qnx-<arch>.cmake` (qcc/q++, `CMAKE_SYSTEM_NAME QNX`, sysroot and find-root setup, `-lsocket` when needed), plus `build-qnx.sh` / `build-qnx.bat`;
   - meson cross file, autotools `configure-qnx.sh`, or `qnx.mk`, depending on the build system detected;
   - `qnx_compat.h`: only the shims the scan found necessary (clock ids, memfd, affinity via run masks, prctl name, endian). They are renamed and macro-mapped, so they can never clash with an SDP that already declares the symbol.
6. **Reports**: an **interactive HTML report** (`report.html`, add `--open` to launch it) showing where the port work is per file, severity filters, search, and every hit in its source context next to the QNX fix. Also terminal output, Markdown (`report.md`), JSON, and **SARIF 2.1.0**. Open `report.sarif` with the SARIF Viewer extension and every finding appears in VS Code's Problems panel next to the QNX Toolkit. Upload it in CI and the findings show up as GitHub code-scanning alerts (`examples/qnx-port-check.yml`). `--fail-on error` gates a pull request on QNX portability.
7. **Optional AI explanations** (`--explain ollama` for a local model, or `--explain gemini` with `$GEMINI_API_KEY`). One request per rule, asking for a minimal `#if defined(__QNX__)` patch. The output is clearly marked *unverified* in the report. The tool is complete without it.

## Validation on real projects

Scans of widely used IoT/messaging and positioning projects (all under 2 s each, no SDP):

| Project | Files / lines | Errors | Warnings | Score | Notable findings |
|---|---|---|---|---|---|
| eclipse-mosquitto | 754 / 121k | 0 | 19 | 83 | `<linux/in.h>` in `net_mosq.c`; epoll back-end behind `WITH_EPOLL`; `-lrt`/`-ldl` in Makefiles |
| zeromq/libzmq | 493 / 92k | 0 | 26 | 79 | epoll poller behind `ZMQ_IOTHREAD_POLLER_USE_EPOLL`; TIPC/VSOCK `<linux/*>` behind feature flags; affinity |
| eclipse-paho/paho.mqtt.c | 115 / 68k | 2 | 3 | 92 | `/proc/version` read in `Log.c`; `-ldl` |
| rtklibexplorer/RTKLIB | 300+ files | 0 | 3 | 94 | bare `pthread` link, missing `-lsocket`, `_POSIX_C_SOURCE 2` in `rtkrcv/vt.c`, `__APPLE__`/else serial switch without QNX (see the codelab) |

`<port project>`: a full port done with this tool is in a companion repository (see the codelab).

### Verified against a real QNX SDP 8.0 (Windows host)

```
> qnx-port-doctor scan mosquitto --sdp %QNX_TARGET%
  SDP: D:\QNX_SDP\target\qnx (20 findings checked against the real headers: 7 available, 13 missing; 7 re-graded)
  errors 0  warnings 19  verify 0  info 38
  portability score 86/100  ->  small: a few targeted patches
```

All 20 header and symbol questions are answered from the installed headers:
- **Confirmed missing:** epoll (12 references, all behind `WITH_EPOLL`) and `getrandom()` (behind `HAVE_GETRANDOM`).
- **Available:** `<malloc.h>` and the glibc memory functions.

That run also drove three fixes:
- guarded code is now checked too;
- comments and valgrind's bundled Linux headers no longer count as declarations;
- Python 3.8–3.11 compatibility.

## Install and use

```bash
pip install git+https://github.com/Madhavan20906/qnx-port-doctor     # or: pip install -e .
qnx-port-doctor scan path/to/project                                 # quick look
qnx-port-doctor scan path/to/project --sdp "$QNX_TARGET" --generate --open  # verified + scaffolding + HTML report
sh path/to/project/qnx/build-qnx.sh                                  # build for QNX (after qnxsdp-env)
qnx-port-doctor rules                                                # list rules
```

On Windows, run `qnxsdp-env.bat` first so `QNX_TARGET` is set, then use the same commands. Use `qnx\build-qnx.bat` for the build.

| Option | Meaning |
|---|---|
| `--sdp DIR` | QNX target dir containing `usr/include` (defaults to `$QNX_TARGET`) |
| `--generate`, `--gen-dir` | write toolchain / build files / `qnx_compat.h` (default `<project>/qnx`) |
| `--arch x86_64\|aarch64le` | target architecture (`aarch64le` output is generated but has not been tested on hardware) |
| `--fail-on error\|warning\|verify` | non-zero exit for CI |
| `--exclude DIR …`, `--vendored` | skip extra dirs / include vendored dirs |
| `--explain ollama\|gemini`, `--model` | optional AI explanations |
| `--open` | open the HTML report in your browser |

## How it uses QNX (evidence for reviewers)

| What | Where |
|---|---|
| Re-grades findings against the installed QNX SDP 8.0 headers (`$QNX_TARGET/usr/include`) | `qnx_port_doctor/sdp.py`: `SDP.header`, `SDP.symbol`, `resolve` |
| Generates QNX toolchains: `qcc -Vgcc_ntox86_64`, `q++ …_cxx`, `CMAKE_SYSTEM_NAME QNX`, sysroot, `-lsocket` | `qnx_port_doctor/generate.py`: `generate` |
| QNX compat shims: `ThreadCtl(_NTO_TCTL_RUNMASK)`, `shm_open(SHM_ANON)`, `pthread_setname_np`, `<gulliver.h>` | `generate.py`: `SHIMS` |
| QNX-native remediation for every rule (`ionotify`, pulses, `timer_create`+`SIGEV_PULSE`, `/proc/self/exefile`, `devctl(DCMD_PROC_*)`, `procmgr_ability`) | `qnx_port_doctor/rules.py` |
| Output is consumed by the QNX Toolkit for VS Code workflow (SARIF → Problems panel) | `qnx_port_doctor/report.py`: `to_sarif` |
| Interactive HTML port survey | `qnx_port_doctor/html_report.py` |

## Development

```bash
pip install -e . pytest && pytest -q
```

## Limitations

- It is a heuristic scanner, not a compiler: macro-generated calls and code paths selected only by the build system can be missed. The final word is always a `qcc` build. The generated toolchain makes that one command away.
- Shims in `qnx_compat.h` are starting points (e.g. affinity covers the calling thread and ≤ 32 CPUs) and are documented as such.

## Project history

Created during the QNX Global Hackathon submission period (Nov 2 – Dec 15, 2026).

## License

MIT
