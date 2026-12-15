"""Resolve 'verify' findings against an installed QNX SDP.

Point at the SDP target tree ($QNX_TARGET, e.g. C:/Users/you/qnx800/target/qnx).
Headers are looked up under usr/include; symbols are matched against an
identifier index built from every header once per run.
"""
import os
import re
from typing import Dict, List, Optional, Set

from .scanner import Finding

_IDENT = re.compile(rb"\b[A-Za-z_][A-Za-z0-9_]{2,}\b")
# Comments and string literals mention APIs without declaring them (e.g. autoconf's
# "Define if you have the 'epoll_create' function" in pyconfig.h): drop them first.
_NOISE = re.compile(rb'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\\n])*"', re.S)
# Header trees in the SDP that describe *other* operating systems for host tools,
# not QNX APIs (valgrind ships copies of Linux kernel interfaces under valgrind/vki).
_SKIP_DIRS = ("valgrind",)


class SDP:
    def __init__(self, target: str):
        self.target = os.path.abspath(target)
        self.inc = os.path.join(self.target, "usr", "include")
        if not os.path.isdir(self.inc):
            raise FileNotFoundError(f"{self.inc} not found: pass the QNX_TARGET directory "
                                    f"(the one containing usr/include)")
        self._idx: Optional[Set[bytes]] = None
        self._where: Dict[bytes, str] = {}
        self.stats = {"checked": 0, "available": 0, "missing": 0}

    def header(self, name: str) -> Optional[str]:
        p = os.path.join(self.inc, *name.split("/"))
        return p if os.path.isfile(p) else None

    def _index(self):
        if self._idx is not None:
            return
        idx: Set[bytes] = set()
        for d, dirs, files in os.walk(self.inc):
            if d == self.inc:
                dirs[:] = [x for x in dirs if x not in _SKIP_DIRS]
            for fn in files:
                p = os.path.join(d, fn)
                if os.path.getsize(p) > 4_000_000:
                    continue
                try:
                    with open(p, "rb") as fh:
                        for ident in _IDENT.findall(_NOISE.sub(b" ", fh.read())):
                            if ident not in idx:
                                idx.add(ident)
                                self._where[ident] = os.path.relpath(p, self.inc)
                except OSError:
                    pass
        self._idx = idx

    def symbol(self, name: str) -> Optional[str]:
        self._index()
        b = name.encode()
        return self._where.get(b) if b in self._idx else None

    def version(self) -> str:
        for cand in ("../../.qnx/version", "../.qnx_version"):
            p = os.path.join(self.target, cand)
            if os.path.isfile(p):
                return open(p).read().strip()
        return os.path.basename(os.path.dirname(self.target)) or "unknown"


def _matched_header(f: Finding) -> Optional[str]:
    m = re.search(r"<([^>]+)>|\"([^\"]+)\"", f.match)
    return (m.group(1) or m.group(2)) if m else None


def resolve(findings: List[Finding], sdp: SDP) -> int:
    """Check findings against the SDP headers and re-grade them in place.

    Returns how many findings changed severity. Counts of everything checked are
    left in sdp.stats: {"checked", "available", "missing"}.

    Findings inside a guard (a Linux-only #if branch, a self-guard or an optional
    feature block) are checked too, because the answer tells the porter whether the
    guarded path could be enabled on QNX. A guarded finding is downgraded when the
    API is available, but never upgraded to an error when it is missing: the guard
    already keeps that code out of a QNX build.
    """
    changed = 0
    stats = {"checked": 0, "available": 0, "missing": 0}
    for f in findings:
        r = f.rule
        if r.sdp_header:
            hdr = _matched_header(f) if r.sdp_header == "__match__" or r.kind == "include" else r.sdp_header
            if not hdr:
                continue
            what, where = f"<{hdr}>", sdp.header(hdr)
        elif r.sdp_symbols:
            syms = [re.sub(r"\s*\($", "", f.match)] if r.sdp_symbols == ["__match__"] else r.sdp_symbols
            if r.kind == "call":
                syms = [re.sub(r"\s*\($", "", f.match)]
            hits = [(s, w) for s, w in ((s, sdp.symbol(s)) for s in syms) if w]
            what, where = (f"'{hits[0][0]}'", hits[0][1]) if hits else (f"'{syms[0]}'", None)
        else:
            continue
        stats["checked"] += 1
        if where:
            stats["available"] += 1
            f.notes.append(f"{what} is available in your SDP ({os.path.relpath(where, sdp.inc) if os.path.isabs(where) else where}): "
                           + ("this guarded path could be enabled on QNX; verify the semantics match."
                              if f.guarded else "availability confirmed; verify the semantics match."))
            if f.severity != "info":
                f.severity = "info"; changed += 1
        else:
            stats["missing"] += 1
            if f.guarded:
                f.notes.append(f"{what} is NOT in your SDP: confirmed missing. Keep this guarded path "
                               f"disabled for QNX.")
                if f.severity == "verify":   # the open question is answered; the guard handles it
                    f.severity = "info"; changed += 1
            else:
                f.notes.append(f"{what} is NOT in your SDP ({sdp.inc}): confirmed missing.")
                if f.severity != "error":
                    f.severity = "error"; changed += 1
    sdp.stats = stats
    return changed
