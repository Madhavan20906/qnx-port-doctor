import os
import subprocess
import sys

from qnx_port_doctor.scanner import scan
from qnx_port_doctor.sdp import SDP, resolve
from qnx_port_doctor.generate import generate

HERE = os.path.dirname(__file__)
SAMPLE = os.path.join(HERE, "fixtures", "sample")


def by_rule(res):
    d = {}
    for f in res.findings:
        d.setdefault(f.rule.id, []).append(f)
    return d


def test_core_rules_fire():
    d = by_rule(scan(SAMPLE))
    for rid in ["epoll", "epoll-call", "prctl", "linux-uapi-header", "linux-clocks",
                "affinity", "memfd", "proc-linux-files", "no-lsocket", "link-rt", "cmake-linux-check"]:
        assert rid in d, rid


def test_comments_and_strings_ignored():
    d = by_rule(scan(SAMPLE))
    assert [f.line for f in d["epoll-call"]] == [19]


def test_linux_guard_and_platform_switch():
    d = by_rule(scan(SAMPLE))
    assert d["eventfd"][0].severity == "info" and d["eventfd"][0].guarded
    assert "platform-switch" in d


def test_feature_and_self_guard(tmp_path):
    (tmp_path / "a.c").write_text(
        "#ifdef WITH_EPOLL\n#include <sys/epoll.h>\n#endif\n"
        "#ifdef CLOCK_BOOTTIME\nint c = CLOCK_BOOTTIME;\n#endif\n"
        "#define SYS_TREE_QOS 2\n")
    d = by_rule(scan(str(tmp_path)))
    assert d["epoll"][0].severity == "warning"
    assert d["linux-clocks"][0].severity == "info"
    assert "nr-syscall" not in d


def test_sdp_resolution(tmp_path):
    inc = tmp_path / "sdp" / "usr" / "include" / "sys"
    inc.mkdir(parents=True)
    (inc / "eventfd.h").write_text("int eventfd(unsigned, int);\n")
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "x.c").write_text("#include <sys/eventfd.h>\n#include <sys/timerfd.h>\n")
    res = scan(str(tmp_path / "p"))
    resolve(res.findings, SDP(str(tmp_path / "sdp")))
    sev = {f.rule.id: f.severity for f in res.findings}
    assert sev == {"eventfd": "info", "timerfd": "error"}


def test_generate_and_cli(tmp_path):
    res = scan(SAMPLE)
    made = generate(res, str(tmp_path), "aarch64le")
    names = {os.path.basename(m) for m in made}
    assert {"qnx_compat.h", "qnx-aarch64le.cmake", "build-qnx.sh"} <= names
    text = open(os.path.join(tmp_path, "qnx_compat.h")).read()
    assert "memfd_create" in text and "ThreadCtl" in text and "CLOCK_MONOTONIC_RAW" in text
    r = subprocess.run([sys.executable, "-m", "qnx_port_doctor", "scan", SAMPLE, "--out", str(tmp_path),
                        "--fail-on", "error", "--no-sdp"], capture_output=True, text=True)
    assert r.returncode == 1 and os.path.exists(os.path.join(tmp_path, "report.sarif"))


def test_windows_only_switch_not_flagged(tmp_path):
    (tmp_path / "w.c").write_text("#ifdef _WIN32\nint a;\n#else\nint b;\n#endif\n"
                                  "#ifndef __APPLE__\nint c;\n#endif\n"
                                  "#ifdef __FreeBSD__\n#define USE_REUSEPORT\n#endif\n")
    d = by_rule(scan(str(tmp_path)))
    assert len(d["platform-switch"]) == 1 and d["platform-switch"][0].line == 9


def test_bare_pthread_link(tmp_path):
    (tmp_path / "CMakeLists.txt").write_text("add_library(x a.c)\ntarget_link_libraries(x m pthread)\n")
    (tmp_path / "a.c").write_text("int a;\n")
    d = by_rule(scan(str(tmp_path)))
    assert "link-dl-pthread" in d


def test_html_report(tmp_path):
    from qnx_port_doctor.html_report import to_html
    html = to_html(scan(SAMPLE), "not used", [])
    assert "<script>" in html and "epoll" in html and "</script" not in html.split("const D = ")[1].split(";\n")[0]


def test_android_branch_is_guarded(tmp_path):
    (tmp_path / "a.c").write_text("#ifdef __ANDROID__\n#include <linux/in.h>\n#endif\n")
    f = by_rule(scan(str(tmp_path)))["linux-uapi-header"][0]
    assert f.severity == "info" and f.guarded


def test_posix_c_source_too_low():
    d = by_rule(scan(SAMPLE))
    hits = [(os.path.basename(f.path), f.line) for f in d.get("posix-c-source-too-low", [])]
    assert hits == [("vt.c", 2)], hits


def test_sdp_checks_guarded_findings(tmp_path):
    # Guarded code is checked too: available -> info with a hint, missing -> note only, never an error.
    inc = tmp_path / "sdp" / "usr" / "include"
    (inc / "sys").mkdir(parents=True)
    (inc / "malloc.h").write_text("void *malloc(unsigned long);\n")
    (inc / "sys" / "random.h").write_text("int getrandom(void *, unsigned long, unsigned);\n")
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "x.c").write_text(
        "#ifdef WITH_TRACKING\n#include <malloc.h>\n#endif\n"
        "#ifdef HAVE_GETRANDOM\nint r(void){ return getrandom(0, 0, 0); }\n#endif\n"
        "#ifdef WITH_EPOLL\n#include <sys/epoll.h>\n#endif\n")
    res = scan(str(tmp_path / "p"))
    sdp = SDP(str(tmp_path / "sdp"))
    resolve(res.findings, sdp)
    by = {f.rule.id: f for f in res.findings}
    assert by["glibc-only-header"].severity == "info"
    assert by["getrandom"].severity == "info"
    assert by["epoll"].severity != "error" and any("NOT in your SDP" in n for n in by["epoll"].notes)
    assert by["getrandom"].severity == "info"
    assert sdp.stats == {"checked": 3, "available": 2, "missing": 1}


def test_sdp_ignores_comments_and_foreign_trees(tmp_path):
    # Real QNX 8.0 SDP case: epoll_create only appears in an autoconf comment
    # (python3.13/pyconfig.h) and in valgrind's copies of Linux syscall tables.
    inc = tmp_path / "sdp" / "usr" / "include"
    (inc / "python3.13").mkdir(parents=True)
    (inc / "valgrind").mkdir()
    (inc / "python3.13" / "pyconfig.h").write_text("/* Define if you have the 'epoll_create' function. */\n")
    (inc / "valgrind" / "vki.h").write_text("int epoll_create(int);\n")
    (inc / "random.h").write_text('int getrandom(void *, unsigned long, unsigned); /* real */\nconst char *s = "epoll_wait";\n')
    sdp = SDP(str(tmp_path / "sdp"))
    assert sdp.symbol("epoll_create") is None
    assert sdp.symbol("epoll_wait") is None
    assert sdp.symbol("getrandom") == "random.h"


def test_sdp_guarded_missing_verify_is_answered(tmp_path):
    # getrandom is absent from the QNX 8.0 SDP; inside HAVE_GETRANDOM it is answered, not an error.
    (tmp_path / "sdp" / "usr" / "include").mkdir(parents=True)
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "r.c").write_text("#ifdef HAVE_GETRANDOM\nint r(void){ return getrandom(0, 0, 0); }\n#endif\n")
    res = scan(str(tmp_path / "p"))
    resolve(res.findings, SDP(str(tmp_path / "sdp")))
    f = [x for x in res.findings if x.rule.id == "getrandom"][0]
    assert f.severity == "info" and any("Keep this guarded path disabled" in n for n in f.notes)
