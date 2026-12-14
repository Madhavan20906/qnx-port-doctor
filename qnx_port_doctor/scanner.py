"""Source and build-file scanner.

C/C++ files are lexed lightly: comments are removed (line numbers kept), string
literals are kept for path rules and blanked for identifier rules, and a
preprocessor stack tracks whether a hit sits inside an `#if __linux__` branch
(downgraded: the project already has an alternative path) and whether platform
switches forget QNX.
"""
import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .rules import RULES, Rule

SRC_EXT = {".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh", ".hxx", ".ipp", ".inl", ".m"}
BUILD_NAMES = {"CMakeLists.txt", "configure.ac", "configure.in", "meson.build", "Makefile",
               "Makefile.am", "Makefile.in", "GNUmakefile", "SConstruct", "BUILD", "build.ninja"}
BUILD_EXT = {".cmake", ".mk", ".am"}
SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", "build", "out", ".cache", "__pycache__",
             "qnx-port-doctor-out"}
VENDOR_DIRS = {"external", "third_party", "third-party", "thirdparty", "3rdparty", "vendor", "deps", "extern",
               "gtest", "googletest", "gmock", "catch2"}
POSIX_OS = {"__linux__", "__linux", "__gnu_linux__", "__APPLE__", "__MACH__", "__FreeBSD__", "__NetBSD__",
            "__OpenBSD__", "__ANDROID__", "__sun"}
FOREIGN_BUILD = re.compile(r"(win32|win64|windows|mingw|msvc|android|ios|darwin|macos|emscripten)", re.I)
FEATURE = re.compile(r"\b\w*(HAVE|WITH|USE|ENABLE|CONFIG|BUILD)_\w+")

OS_TOKENS = re.compile(r"\b(__linux__|__linux|__gnu_linux__|__APPLE__|__MACH__|__FreeBSD__|"
                       r"__NetBSD__|__OpenBSD__|_WIN32|__CYGWIN__|__ANDROID__|__sun)\b")
QNX_TOKENS = re.compile(r"\b(__QNX__|__QNXNTO__|__QNX)\b")
LINUX_POS = re.compile(r"(?<![!\w])(defined\s*\(?\s*)?(__linux__|__linux|__gnu_linux__|__ANDROID__)\b")


@dataclass
class Finding:
    rule: Rule
    path: str
    line: int
    col: int
    snippet: str
    severity: str
    match: str
    notes: List[str] = field(default_factory=list)
    guarded: bool = False
    context: List[str] = field(default_factory=list)   # source lines around the hit
    ctx_start: int = 0                                  # line number of context[0]


@dataclass
class ScanResult:
    root: str
    findings: List[Finding]
    files_scanned: int
    lines_scanned: int
    build_system: str
    uses_sockets: bool
    socket_linked: bool


def _strip(lines: List[str]):
    """Return (code_with_strings, code_without_strings) per line, comments removed."""
    out_s, out_n = [], []
    in_block = False
    for raw in lines:
        s, n = [], []
        i, L = 0, len(raw)
        while i < L:
            c = raw[i]
            if in_block:
                if raw.startswith("*/", i):
                    in_block = False
                    i += 2
                else:
                    i += 1
                continue
            if raw.startswith("/*", i):
                in_block = True; i += 2; continue
            if raw.startswith("//", i):
                break
            if c in "\"'":
                q, j = c, i + 1
                while j < L and raw[j] != q:
                    j += 2 if raw[j] == "\\" else 1
                lit = raw[i:j + 1]
                s.append(lit); n.append(q + " " * (len(lit) - 2) + q if len(lit) >= 2 else lit)
                i = j + 1
                continue
            s.append(c); n.append(c); i += 1
        out_s.append("".join(s)); out_n.append("".join(n))
    return out_s, out_n


class _PP:
    """Minimal #if/#elif/#else/#endif tracker."""

    def __init__(self):
        self.stack = []   # frames: dict(start, conds[list], branch_cond, in_else)

    def feed(self, code: str, lineno: int, emit_switch):
        m = re.match(r"\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b(.*)", code)
        if not m:
            return
        kw, rest = m.group(1), m.group(2).strip()
        if kw in ("if", "ifdef", "ifndef"):
            cond = ("!" if kw == "ifndef" else "") + rest
            self.stack.append({"start": lineno, "conds": [cond], "branch": cond, "else": False})
        elif kw == "elif" and self.stack:
            self.stack[-1]["conds"].append(rest); self.stack[-1]["branch"] = rest
        elif kw == "else" and self.stack:
            self.stack[-1]["else"] = True; self.stack[-1]["branch"] = "#else"
        elif kw == "endif" and self.stack:
            f = self.stack.pop()
            alltext = " ".join(f["conds"])
            if QNX_TOKENS.search(alltext):
                return
            # Only chains that positively select a POSIX OS matter: `#ifdef _WIN32 ... #else`
            # or `#ifndef __APPLE__` already send QNX down the generic POSIX path.
            pos = set()
            for c in f["conds"]:
                if c.startswith("!"):
                    continue
                for t in OS_TOKENS.findall(c):
                    if not re.search(r"!\s*(defined\s*\(?\s*)?" + t, c):
                        pos.add(t)
            if pos & POSIX_OS:
                emit_switch(f, sorted(pos))

    def positive_conds(self):
        return [f["branch"] for f in self.stack
                if f["branch"] != "#else" and not f["branch"].startswith("!")]

    def linux_guarded(self) -> bool:
        for f in self.stack:
            b = f["branch"]
            if b != "#else" and not b.startswith("!") and LINUX_POS.search(b) \
                    and not re.search(r"!\s*defined\s*\(?\s*(__linux|__ANDROID__)", b):
                return True
        return False


def _compile(rule: Rule):
    if rule.kind == "include":
        return re.compile(r"#\s*include\s*[<\"]" + re.escape(rule.pattern) + r"[>\"]")
    if rule.kind == "call":
        return re.compile(r"(?<![\w.>:])(?:" + rule.pattern + r")\s*\(")
    return re.compile(rule.pattern)


_COMPILED = [(r, _compile(r)) for r in RULES if r.kind != "build" and r.id != "platform-switch"]
_BUILD = [(r, re.compile(r.pattern)) for r in RULES if r.kind == "build" and r.id != "no-lsocket"]
_SWITCH = next(r for r in RULES if r.id == "platform-switch")
_NO_SOCK = next(r for r in RULES if r.id == "no-lsocket")


def _uses_strings(rule: Rule) -> bool:
    return '"' in rule.pattern or rule.kind == "include" or "include" in rule.pattern


def scan_file(path: str, rel: str, findings: List[Finding]) -> (int, bool):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return 0, False
    code_s, code_n = _strip(lines)
    pp = _PP()
    uses_sock = False

    def emit_switch(frame, oses):
        has_else = frame["else"]
        msg = ("QNX falls through to the #else branch" if has_else
               else "QNX matches no branch: code inside is silently compiled out")
        st = frame["start"] - 1
        findings.append(Finding(_SWITCH, rel, frame["start"], 1, lines[st].strip()[:160],
                                "info", ",".join(oses),
                                notes=[f"Chain names {', '.join(oses)} but not __QNX__; {msg}."],
                                context=[l[:200] for l in lines[st:st + 5]], ctx_start=st + 1))

    for idx, (cs, cn) in enumerate(zip(code_s, code_n)):
        lineno = idx + 1
        pp.feed(cs, lineno, emit_switch)
        if "sys/socket.h" in cs or re.search(r"(?<![\w.>:])socket\s*\(", cn):
            uses_sock = True
        guarded = None
        for rule, rx in _COMPILED:
            text = cs if _uses_strings(rule) else cn
            for m in rx.finditer(text):
                if guarded is None:
                    guarded = pp.linux_guarded()
                    conds = pp.positive_conds()
                f = Finding(rule, rel, lineno, m.start() + 1, lines[idx].strip()[:160],
                            rule.severity, m.group(0).strip())
                lo = max(0, idx - 2)
                f.context, f.ctx_start = [l[:200] for l in lines[lo:idx + 3]], lo + 1
                tok = re.search(r"[A-Za-z_]\w*", re.sub(r"^#\s*include\s*", "", f.match))
                tok = tok.group(0) if tok else ""
                if rule.severity in ("error", "warning", "verify"):
                    feat = next((fm.group(0) for c in conds for fm in [FEATURE.search(c)] if fm), None)
                    if tok and any(re.search(r"\b" + re.escape(tok) + r"\b", c) for c in conds):
                        f.guarded = True; f.severity = "info"
                        f.notes.append(f"Self-guarded: the enclosing #if tests '{tok}', so it compiles out "
                                       "where unavailable. Check the fallback is acceptable on QNX.")
                    elif guarded:
                        f.guarded = True; f.severity = "info"
                        f.notes.append("Inside a Linux/Android-only #if branch: make sure the #else path "
                                       "builds and is correct on QNX.")
                    elif feat:
                        f.guarded = True
                        if f.severity == "error":
                            f.severity = "warning"
                        f.notes.append(f"Inside optional feature block '{feat}': turn that option off in the "
                                       "QNX build, or provide a QNX implementation.")
                findings.append(f)
                break   # one hit per rule per line
    return len(lines), uses_sock


def scan_build_file(path: str, rel: str, findings: List[Finding]) -> (int, bool):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return 0, False
    links_socket = False
    for idx, line in enumerate(lines):
        stripped = line.split("#", 1)[0] if not line.lstrip().startswith("#") else ""
        if re.search(r"-lsocket\b|\bsocket\b\s*\)|\bsocket\b", stripped) and \
                re.search(r"link|LIBS|-l", stripped, re.I):
            links_socket = True
        for rule, rx in _BUILD:
            m = rx.search(stripped)
            if m:
                lo = max(0, idx - 2)
                findings.append(Finding(rule, rel, idx + 1, m.start() + 1, line.strip()[:160],
                                        rule.severity, m.group(0).strip(),
                                        context=[l[:200] for l in lines[lo:idx + 3]], ctx_start=lo + 1))
    return len(lines), links_socket


def detect_build_system(root: str) -> str:
    names = set(os.listdir(root))
    if "CMakeLists.txt" in names:
        return "cmake"
    if "meson.build" in names:
        return "meson"
    if "configure.ac" in names or "configure.in" in names or "configure" in names:
        return "autotools"
    if names & {"Makefile", "GNUmakefile", "makefile"}:
        return "make"
    return "unknown"


def scan(root: str, exclude: Optional[List[str]] = None, vendored: bool = False) -> ScanResult:
    root = os.path.abspath(root)
    exclude = [os.path.normpath(e) for e in (exclude or [])]
    findings: List[Finding] = []
    nfiles = nlines = 0
    uses_sock = linked = False
    build_files = []
    for d, dirs, files in os.walk(root):
        rel_d = os.path.relpath(d, root)
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")
                         and (vendored or x.lower() not in VENDOR_DIRS)
                         and os.path.normpath(os.path.join(rel_d, x)) not in exclude)
        for fn in sorted(files):
            p = os.path.join(d, fn)
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            ext = os.path.splitext(fn)[1].lower()
            if ext in SRC_EXT:
                n, s = scan_file(p, rel, findings)
                nfiles += 1; nlines += n; uses_sock |= s
            elif (fn in BUILD_NAMES or ext in BUILD_EXT or fn.startswith("Makefile")) \
                    and not FOREIGN_BUILD.search(fn):
                n, l = scan_build_file(p, rel, findings)
                nfiles += 1; nlines += n; linked |= l
                build_files.append(rel)
    if uses_sock and not linked and build_files:
        top = sorted(build_files, key=lambda r: (r.count("/"), r))[0]
        findings.append(Finding(_NO_SOCK, top, 1, 1, "(project uses BSD sockets)", "warning", "socket"))
    findings.sort(key=lambda f: (f.path, f.line))
    return ScanResult(root, findings, nfiles, nlines, detect_build_system(root), uses_sock, linked)
