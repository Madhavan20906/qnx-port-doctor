"""Portability rules: Linux/glibc constructs and what to do on QNX 8.0.

Severity levels
  error   : not available on QNX; the build or the feature will fail.
  warning : exists on QNX but behaves differently, or needs a different link setup.
  verify  : availability depends on the QNX SDP release; run with --sdp to resolve
            automatically against the installed QNX headers.
  info    : portability smell worth a look (e.g. platform switch without QNX).

When an SDP is given (--sdp or $QNX_TARGET), rules that name `sdp_header` or
`sdp_symbols` are re-graded against the real headers: found -> downgraded to
info ("available in your SDP"), missing -> upgraded to error ("confirmed absent").
"""
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Rule:
    id: str
    kind: str                 # include | call | ident | regex | build
    pattern: str              # header name, identifier, or regex
    severity: str
    title: str
    fix: str
    qnx_api: List[str] = field(default_factory=list)
    sdp_header: Optional[str] = None
    sdp_symbols: List[str] = field(default_factory=list)
    shim: Optional[str] = None   # key into generate.SHIMS


R = Rule
RULES: List[Rule] = [
    # ---------------- headers that only exist on Linux ----------------
    R("linux-uapi-header", "regex", r"#\s*include\s*<linux/[^>]+>", "error",
      "Linux kernel UAPI header",
      "There is no <linux/*> tree on QNX. Replace with the POSIX/QNX equivalent: "
      "<linux/can.h> -> QNX CAN dev-can-* resource manager API, <linux/i2c-dev.h> -> "
      "QNX i2c devctl() API (<hw/i2c.h>), <linux/spi/spidev.h> -> <hw/spi-master.h>, "
      "<linux/input.h> -> QNX Input/Screen events."),
    R("posix-c-source-too-low", "regex",
      r"#\s*define\s+_POSIX_C_SOURCE\s+(1|2|199009L?|199209L?)\b", "warning",
      "_POSIX_C_SOURCE below POSIX.1b-1993",
      "QNX's strict headers stop the build when this file reaches <pthread.h> or <sched.h> "
      "(directly or through a project header) with _POSIX_C_SOURCE below 199309L: "
      "'#error POSIX Threads needs P1003.1b-1993 or later'. glibc accepts it, so it goes "
      "unnoticed on Linux. Raise it to 200112L (or 200809L); that only exposes more interfaces. "
      "Found in RTKLIB's rtkrcv/vt.c during a real QNX 8.0 port.",
      ["#define _POSIX_C_SOURCE 200112L"]),
    R("asm-header", "regex", r"#\s*include\s*<asm/[^>]+>", "error",
      "Linux <asm/*> header", "Remove; use <stdint.h>, <gulliver.h> (endianness) or compiler builtins."),
    R("epoll", "include", "sys/epoll.h", "error", "epoll (Linux-only event API)",
      "Use poll()/select() for portable code, or the QNX-native pattern: ionotify() with a "
      "pulse event on a channel, then MsgReceive(). If the project already supports kqueue "
      "or poll back-ends (libevent, libuv, ASIO), select the poll back-end for QNX. "
      "An epoll emulation library is also maintained at github.com/qnx-ports/epoll.",
      ["poll()", "ionotify()", "MsgReceive()"], sdp_header="sys/epoll.h"),
    R("epoll-call", "call", "epoll_(create1?|ctl|wait|pwait)", "error", "epoll call",
      "See rule 'epoll'.", ["poll()", "ionotify()"], sdp_symbols=["epoll_create"]),
    R("inotify", "include", "sys/inotify.h", "verify", "inotify file-change notification",
      "QNX libc provides an inotify interface, but which events are delivered depends on the "
      "filesystem resource manager. Test on your target filesystem; fall back to periodic stat().",
      ["inotify_init()", "stat()"], sdp_header="sys/inotify.h"),
    R("eventfd", "include", "sys/eventfd.h", "verify", "eventfd",
      "If absent in your SDP: replace with a pipe() pair, or with a QNX pulse "
      "(MsgSendPulse()) when the waiter is already a channel receiver.",
      ["pipe()", "MsgSendPulse()"], sdp_header="sys/eventfd.h"),
    R("timerfd", "include", "sys/timerfd.h", "verify", "timerfd",
      "If absent in your SDP: use timer_create() with SIGEV_PULSE to deliver ticks as messages "
      "(the QNX-native periodic timer pattern), or poll() with a computed timeout.",
      ["timer_create()", "SIGEV_PULSE_INIT()"], sdp_header="sys/timerfd.h"),
    R("signalfd", "include", "sys/signalfd.h", "verify", "signalfd",
      "If absent in your SDP: use sigwaitinfo() in a dedicated thread, or SIGEV_PULSE events.",
      ["sigwaitinfo()"], sdp_header="sys/signalfd.h"),
    R("prctl", "include", "sys/prctl.h", "error", "prctl() (Linux process control)",
      "PR_SET_NAME -> pthread_setname_np(); PR_SET_PDEATHSIG -> have the parent own a channel "
      "and watch for _PULSE_CODE_DISCONNECT; capabilities -> procmgr_ability().",
      ["pthread_setname_np()", "procmgr_ability()"], shim="setname"),
    R("prctl-call", "call", "prctl", "error", "prctl() call", "See rule 'prctl'.", shim="setname"),
    R("sysinfo", "include", "sys/sysinfo.h", "error", "sysinfo() (Linux)",
      "CPU count -> sysconf(_SC_NPROCESSORS_ONLN); physical memory -> sysconf(_SC_PHYS_PAGES) * "
      "sysconf(_SC_PAGESIZE); uptime -> clock_gettime(CLOCK_MONOTONIC).",
      ["sysconf()"], sdp_header="sys/sysinfo.h"),
    R("vfs-statfs", "include", "sys/vfs.h", "warning", "Linux statfs() via <sys/vfs.h>",
      "Use POSIX statvfs() from <sys/statvfs.h>.", ["statvfs()"], sdp_header="sys/vfs.h"),
    R("sendfile-h", "include", "sys/sendfile.h", "verify", "Linux sendfile()",
      "Linux sendfile() signature differs from BSD. Use a read()/write() loop if absent.",
      sdp_header="sys/sendfile.h"),
    R("auxv", "include", "sys/auxv.h", "error", "getauxval() / auxiliary vector",
      "Read CPU features from the QNX system page (SYSPAGE_ENTRY(cpuinfo)) or use compiler "
      "builtins such as __builtin_cpu_supports().", ["SYSPAGE_ENTRY()"], sdp_header="sys/auxv.h"),
    R("execinfo", "include", "execinfo.h", "verify", "glibc backtrace()",
      "QNX ships libbacktrace (<backtrace.h>, bt_get_backtrace()); link -lbacktrace.",
      ["bt_get_backtrace()"], sdp_header="execinfo.h"),
    R("glibc-only-header", "regex",
      r"#\s*include\s*<(error\.h|mcheck\.h|gnu/libc-version\.h|malloc\.h|features\.h|mntent\.h)>",
      "verify", "glibc-specific header",
      "Check the header exists in the QNX SDP; replace error() with fprintf(stderr,...)+exit(), "
      "mntent with the QNX /proc/mount or statvfs().", sdp_header="__match__"),
    R("endian-h", "include", "endian.h", "verify", "<endian.h> byte-order macros",
      "QNX's native header is <gulliver.h> (ENDIAN_LE16/ENDIAN_BE32/ENDIAN_RET32 ...); "
      "<sys/endian.h> may also be present.", ["<gulliver.h>"], sdp_header="endian.h", shim="endian"),
    R("capability", "include", "sys/capability.h", "error", "Linux capabilities (libcap)",
      "Use QNX procmgr_ability() to grant or drop abilities such as PROCMGR_AID_IO.",
      ["procmgr_ability()"]),

    # ---------------- calls / identifiers ----------------
    R("syscall", "call", "syscall", "error", "raw syscall()",
      "QNX is a microkernel: there is no Linux syscall table. Replace with the libc call "
      "(e.g. SYS_gettid -> gettid() or pthread_self()).", ["pthread_self()"]),
    R("nr-syscall", "regex", r"\b(__NR_\w+|SYS_(gettid|getrandom|futex|tgkill|tkill|clone3?|epoll_\w+|"
      r"memfd_create|perf_event_open|bpf|io_uring_\w+|seccomp|statx|copy_file_range|getcpu|rseq|"
      r"pidfd_\w+|membarrier|sched_\w+|ioprio_\w+|gettimeofday|clock_gettime|close_range))\b", "error", "Linux syscall number",
      "See rule 'syscall'."),
    R("affinity", "call", "(sched_setaffinity|sched_getaffinity|pthread_setaffinity_np|pthread_getaffinity_np)",
      "error", "Linux CPU affinity API",
      "QNX uses run masks: ThreadCtl(_NTO_TCTL_RUNMASK, (void *)(uintptr_t)mask) for <= 32 CPUs, "
      "or _NTO_TCTL_RUNMASK_GET_AND_SET_INHERIT with a struct _thread_runmask for more.",
      ["ThreadCtl()"], shim="affinity"),
    R("cpu-set", "regex", r"\b(cpu_set_t|CPU_SET|CPU_ZERO|CPU_ISSET)\b", "error",
      "cpu_set_t affinity mask", "See rule 'affinity'.", shim="affinity"),
    R("memfd", "call", "memfd_create", "error", "memfd_create()",
      "Use shm_open(SHM_ANON, O_RDWR | O_CREAT, 0600): an anonymous shared memory object.",
      ["shm_open(SHM_ANON)"], shim="memfd"),
    R("mremap", "call", "mremap", "error", "mremap() (Linux)",
      "munmap() + mmap() a new region and copy, or reserve a large region up front."),
    R("map-linux-flags", "regex", r"\bMAP_(POPULATE|HUGETLB|LOCKED|NORESERVE|GROWSDOWN|STACK)\b",
      "warning", "Linux-specific mmap() flag",
      "Remove the flag for QNX; use mlock()/mlockall() to pre-fault and pin memory "
      "(recommended for real-time paths).", ["mlockall()"]),
    R("linux-clocks", "regex", r"\bCLOCK_(MONOTONIC_RAW|BOOTTIME|REALTIME_COARSE|MONOTONIC_COARSE|TAI)\b",
      "error", "Linux-specific clock id",
      "Use CLOCK_MONOTONIC (or ClockCycles() for cycle-accurate timestamps).",
      ["CLOCK_MONOTONIC", "ClockCycles()"], shim="clocks"),
    R("clone", "call", "(clone|unshare|setns|pivot_root)", "error", "Linux namespaces / clone()",
      "Use posix_spawn()/fork()+exec(); isolation on QNX comes from separate processes, "
      "procmgr_ability() and security policies (secpol).", ["posix_spawn()", "procmgr_ability()"]),
    R("splice", "call", "(splice|vmsplice|tee|copy_file_range)", "error", "Linux zero-copy call",
      "Use a read()/write() loop, or shared memory (shm_open + mmap) between processes."),
    R("getrandom", "call", "getrandom", "verify", "getrandom()",
      "If absent in your SDP: read /dev/random or /dev/urandom.", sdp_symbols=["getrandom"]),
    R("gettid", "call", "gettid", "verify", "gettid()",
      "On QNX, pthread_self() returns the thread id within the process; gettid() may exist "
      "in newer SDPs.", ["pthread_self()"], sdp_symbols=["gettid"]),
    R("proc-linux-files", "regex",
      r"\"/proc/(cpuinfo|meminfo|stat|loadavg|uptime|version|mounts|net/[\w/]+|sys/[\w/]+)\"",
      "error", "Linux /proc file",
      "QNX's /proc is a process filesystem accessed with devctl(), not text files. "
      "cpuinfo -> SYSPAGE_ENTRY(cpuinfo) / sysconf(_SC_NPROCESSORS_ONLN); meminfo -> "
      "sysconf(_SC_PHYS_PAGES); uptime -> clock_gettime(CLOCK_MONOTONIC).", ["sysconf()", "SYSPAGE_ENTRY()"]),
    R("proc-self-exe", "regex", r"\"/proc/(self|%d|%u)/exe\"", "error", "/proc/self/exe",
      "On QNX read /proc/self/exefile (contains the executable path).", ["/proc/self/exefile"]),
    R("proc-pid-files", "regex", r"\"/proc/(self|%d|%u)/(stat|status|maps|fd|cmdline|task)\b",
      "warning", "Linux /proc/<pid> text file",
      "Use devctl() on /proc/<pid>/as (DCMD_PROC_INFO, DCMD_PROC_MAPINFO, ...) from <sys/procfs.h>.",
      ["devctl(DCMD_PROC_INFO)"]),
    R("dev-shm", "regex", r"\"/dev/shm/", "warning", "/dev/shm path",
      "Use shm_open(\"/name\", ...) rather than files under /dev/shm.", ["shm_open()"]),
    R("glibc-ident", "regex",
      r"\b(program_invocation_name|program_invocation_short_name|secure_getenv|mallinfo2|"
      r"malloc_trim|malloc_usable_size|pthread_tryjoin_np|pthread_timedjoin_np|PTHREAD_MUTEX_ADAPTIVE_NP|"
      r"SA_RESTORER|O_TMPFILE|O_PATH)\b",
      "verify", "glibc / Linux extension", "Check availability in the SDP; most have a POSIX "
      "alternative (argv[0], getenv, pthread_join with a timer, open+unlink).", sdp_header=None,
      sdp_symbols=["__match__"]),
    R("gnu-strerror-r", "regex", r"\bchar\s*\*\s*\w+\s*=\s*strerror_r\s*\(", "warning",
      "GNU strerror_r() return type", "QNX implements the POSIX version (returns int, fills the "
      "buffer). Use the buffer, not the return value."),

    # ---------------- preprocessor ----------------
    R("platform-switch", "regex", r"#\s*(el)?if.*\b(__linux__|__APPLE__|__FreeBSD__|_WIN32)\b", "info",
      "platform switch", "Handled specially: reported when a platform chain names other OSes "
      "but never __QNX__/__QNXNTO__."),

    # ---------------- build files ----------------
    R("link-rt", "build", r"(-lrt\b|(target_link_libraries|link_libraries|find_library)\s*\([^)#]*\brt\b|\"rt\"|'rt')", "warning",
      "links librt", "QNX has no librt; the functions are in libc. Remove for QNX "
      "(CMake: if(NOT CMAKE_SYSTEM_NAME STREQUAL \"QNX\") ... )."),
    R("link-dl-pthread", "build", r"(-ldl\b|-lpthread\b|(target_link_libraries|link_libraries)\s*\([^)#]*\b(pthread|dl)\b)", "warning",
      "links libdl / libpthread", "On QNX these live in libc. Prefer Threads::Threads and "
      "${CMAKE_DL_LIBS} in CMake, which resolve correctly for QNX."),
    R("no-lsocket", "build", r"__NEEDS_SOCKET__", "warning", "socket code without -lsocket",
      "QNX keeps BSD socket functions in libsocket: add -lsocket (CMake: target_link_libraries(... socket))."),
    R("cmake-linux-check", "build", r"CMAKE_SYSTEM_NAME\s+(STREQUAL|MATCHES)\s+\"?Linux|\bif\s*\(\s*LINUX\b|"
      r"UNIX\s+AND\s+NOT\s+APPLE", "info", "CMake branch assumes UNIX == Linux",
      "Add a QNX branch: if(CMAKE_SYSTEM_NAME STREQUAL \"QNX\")."),
    R("autotools-linux", "build", r"\*-linux\*\)|\blinux-gnu\b", "info",
      "configure script matches only *-linux*", "Add a *-nto-qnx* case to the host match."),
]
