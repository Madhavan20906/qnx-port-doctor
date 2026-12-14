# Codelab: Port a Linux C library to QNX 8.0, using RTKLIB as the worked example

**Duration:** about 60 minutes · **Level:** intermediate C · **You'll need:** a Windows or Linux host, QNX SDP 8.0 (free through QNX Everywhere), a QNX 8.0 x86_64 target (a VMware VM created with the QNX Toolkit for VS Code works), git, CMake ≥ 3.16, Ninja, Python ≥ 3.8.

## What you'll build

You'll take [RTKLIB](https://github.com/rtklibexplorer/RTKLIB), a widely used open-source GNSS positioning library that has never targeted QNX, and:

1. find everything that blocks it from building on QNX, before compiling anything;
2. write three small, upstreamable patches;
3. cross-build it with `qcc` through CMake;
4. prove on a QNX target that it computes **the same positions as on Linux**.

The method works for most CMake-based C libraries. The finished result is at [rtklib-qnx](https://github.com/Madhavan20906/rtklib-qnx).

---

## Step 1: Set up the environment (10 min)

Every QNX command-line tool needs the SDP environment. Open a terminal and run:

```bat
:: Windows
%USERPROFILE%\qnx800\qnxsdp-env.bat
```
```sh
# Linux
source ~/qnx800/qnxsdp-env.sh
```

Check that it worked:

```sh
qcc -V            # lists the available targets, including gcc_ntox86_64
echo %QNX_TARGET% # Windows (Linux: echo $QNX_TARGET); points at .../qnx800/target/qnx
```

`QNX_TARGET` is the directory that holds the QNX headers (`usr/include`) and libraries. Remember it: in Step 3 we check findings against the real headers in it.

Install the scanner and get the code:

```sh
pip install git+https://github.com/Madhavan20906/qnx-port-doctor
pip install cmake ninja
git clone https://github.com/rtklibexplorer/RTKLIB.git
```

---

## Step 2: Understand what "porting to QNX" really means (5 min)

QNX 8.0 is POSIX, so most C code compiles unchanged. Ports break on the places where code assumes **Linux** rather than POSIX:

| Linux assumption | QNX reality |
|---|---|
| `epoll`, `timerfd`, `signalfd` | not Linux-compatible; use `poll()`, or QNX-native `ionotify()` / `timer_create()` with pulses |
| `<linux/*.h>` kernel headers | don't exist |
| `-lrt`, `-lpthread` link flags | those functions live in QNX's libc |
| sockets "just work" | BSD sockets live in **libsocket**, so you need `-lsocket` |
| `/proc/cpuinfo`, `/proc/meminfo` text files | QNX's `/proc` is a process filesystem accessed with `devctl()` |
| CPU affinity with `cpu_set_t` | QNX uses run masks (`ThreadCtl(_NTO_TCTL_RUNMASK, …)`) |

Grepping for all of that by hand is slow and noisy, so we automate it.

---

## Step 3: Scan before you compile (10 min)

```sh
qnx-port-doctor scan RTKLIB --sdp %QNX_TARGET% --generate
```

Read the output top to bottom:

- **Errors and warnings** are things that will break. For RTKLIB it reports two: `target_link_libraries(rtklib m pthread)` in `src/CMakeLists.txt` hard-codes a Linux library name, and the project uses BSD sockets without linking `libsocket`.
- **Platform switches**: it flags `#ifdef __APPLE__ … #else` blocks in `src/stream.c` that never mention `__QNX__`, so QNX falls into the Linux `#else`. Keep that one in mind; it comes back in Step 7.
- **`--sdp`** re-checks uncertain findings against the headers in your SDP. A finding that says *"confirmed missing"* has been verified against your QNX 8.0 install, not guessed.
- **Info** findings are context. RTKLIB uses `CLOCK_MONOTONIC_RAW` inside `#ifdef CLOCK_MONOTONIC_RAW`, so the tool marks it *self-guarded*: it compiles out on QNX by itself.
- **`--generate`** wrote `RTKLIB/qnx/qnx-x86_64.cmake`, a CMake toolchain file for QNX.

Open the toolchain and read it. The key lines are:

```cmake
set(CMAKE_SYSTEM_NAME QNX)                 # CMake has built-in QNX platform support
set(CMAKE_C_COMPILER qcc)
set(CMAKE_C_COMPILER_TARGET gcc_ntox86_64) # = qcc -Vgcc_ntox86_64
set(CMAKE_SYSROOT $ENV{QNX_TARGET})
```

The full report is in `RTKLIB/qnx-port-doctor-out/report.md`. To see findings in VS Code, open `report.sarif` with the *SARIF Viewer* extension.

---

## Step 4: Try the build and let it fail (5 min)

```sh
cd RTKLIB
cmake -S . -B build-qnx -G Ninja -DCMAKE_TOOLCHAIN_FILE=qnx/qnx-x86_64.cmake
```

**It fails before compiling a single file:**

```
Could NOT find BLAS (missing: BLAS_LIBRARIES)
```

The unit-test directory declares `find_package(BLAS REQUIRED)`. The QNX SDP doesn't ship BLAS, and RTKLIB only uses BLAS when built with `-DLAPACK`. The scanner rated RTKLIB 96/100 ("trivial"), yet the project doesn't even configure: a static scanner can't know that a dependency is *unnecessary* or *missing from your SDP*. Scan first, then always confirm with a real build.

---

## Step 5: Write patch 1, making BLAS optional (5 min)

In `test/utest/CMakeLists.txt`, replace the two `REQUIRED` lookups:

```cmake
find_package(BLAS   QUIET)
find_package(LAPACK QUIET)
if(BLAS_FOUND AND LAPACK_FOUND)
    set(BASE_LIBRARIES ${BLAS_LIBRARIES} ${LAPACK_LIBRARIES})
else()
    set(BASE_LIBRARIES "")
    message(STATUS "BLAS/LAPACK not found: unit tests use rtklib's internal matrix routines")
endif()
```

**Upstreaming tip:** this fix helps minimal Linux hosts too. Frame patches as general improvements, not "QNX hacks", and maintainers are far more likely to merge them.

---

## Step 6: Write patch 2, linking correctly (5 min)

In `src/CMakeLists.txt`, the non-Windows branch says `target_link_libraries(rtklib m pthread)`. Replace it with:

```cmake
find_package(Threads REQUIRED)
target_link_libraries(rtklib m Threads::Threads)
if(CMAKE_SYSTEM_NAME STREQUAL "QNX")
  target_link_libraries(rtklib socket)   # BSD sockets live in libsocket on QNX
endif()
```

`Threads::Threads` resolves to the right thing on every platform, so CMake handles QNX's "pthreads are in libc" for you.

---

## Step 7: Write patch 3, QNX serial bit rates (10 min)

Configure again and build:

```sh
cmake -S . -B build-qnx -G Ninja -DCMAKE_TOOLCHAIN_FILE=qnx/qnx-x86_64.cmake
cmake --build build-qnx
```

`src/stream.c` fails on `B460800` and `B921600`. This is the platform switch the scanner flagged in Step 3: there's an `__APPLE__` branch and a "regular Linux" `#else`, and QNX falls into the Linux one.

On QNX, a `speed_t` value *is* the bit rate (`B9600` is defined as `9600`), so rates without a `B…` macro can be passed directly. Add a branch before the Linux `#else`:

```c
#elif defined(__QNX__)
    /* QNX: speed_t is the numeric bit rate, so pass rates above B115200 directly */
    const int br[]={300,600,1200,2400,4800,9600,19200,38400,57600,115200,230400,460800,921600};
    const speed_t bs[]={300,600,1200,2400,4800,9600,19200,38400,57600,115200,230400,460800,921600};
```

Check the claim against your own SDP instead of trusting this codelab: open `%QNX_TARGET%\usr\include\termios.h` and look at how `B9600` is defined.

Build again. It should now complete, producing `lib/librtklib.so` and the console apps in `bin/`.

---

## Step 8: Prove it works on QNX: same answers as Linux (10 min)

"It compiles" isn't a port. A positioning library has to produce *the same positions*.

1. **On a Linux host** (or in CI), build the same patched source natively and save reference outputs:
   ```sh
   bin/rnx2rtkp -p 2 -f 2 -sys G -m 15 -r -3978241.958 3382840.234 3649900.853 \
       test/data/rinex/07590920.05o test/data/rinex/30400920.05o test/data/rinex/30400920.05n \
       -o expected/kinematic.pos
   ```
2. **Copy to the QNX target** the binaries, `lib/librtklib.so`, `test/data` and `expected/`:
   ```sh
   scp -r stage root@<target-ip>:rtklib
   ```
3. **On the target**, run the same command (with `LD_LIBRARY_PATH` pointing at `lib/`) and compare epoch by epoch: same timestamps, same fix quality, positions within 1e-7°. Don't use a plain `diff`: `.pos` headers contain paths and timestamps.

QNX target images don't ship Python or ctest, so write the comparison in POSIX `sh` + `awk`. A ready-made runner is [`scripts/run_tests_qnx.sh`](https://github.com/Madhavan20906/rtklib-qnx/blob/main/scripts/run_tests_qnx.sh). It runs RTKLIB's unit tests plus five positioning modes and receiver decoding, then prints `34 passed, 0 failed`.

---

## Step 9: Package it for upstream and the community (5 min)

```sh
git add -A && git commit -s -m "cmake: link Threads::Threads, and libsocket on QNX"
git format-patch -3 -o patches/
```

- **One concern per commit**, with the *why* in the message.
- **Keep Linux behaviour unchanged**, and say so in the PR.
- For the QNX ecosystem, a **separate repository** that pins the upstream commit and holds the patches, toolchain, build script and test runner (not a fork) is easy to review and easy to reproduce.

---

## What you learned

- QNX is POSIX; ports break on Linux assumptions: link libraries, Linux-only APIs, `/proc`, termios constants.
- Scan first (`qnx-port-doctor --sdp`), then let a real `qcc` build confirm.
- `CMAKE_SYSTEM_NAME QNX` + `qcc` + `CMAKE_SYSROOT=$QNX_TARGET` is a complete CMake toolchain.
- Verify a port by comparing *outputs* with Linux, not just by compiling.

**Next:** run RTKLIB's real-time solver at `SCHED_FIFO` priority under CPU load and measure per-epoch latency. The [`rtkbench`](https://github.com/Madhavan20906/rtklib-qnx/blob/main/bench/rtkbench.c) tool in rtklib-qnx shows how.
