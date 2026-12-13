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


class SDP:
    def __init__(self, target: str):
        self.target = os.path.abspath(target)
        self.inc = os.path.join(self.target, "usr", "include")
        if not os.path.isdir(self.inc):
            raise FileNotFoundError(f"{self.inc} not found: pass the QNX_TARGET directory "
                                    f"(the one containing usr/include)")
        self._idx: Optional[Set[bytes]] = None
        self._where: Dict[bytes, str] = {}

    def header(self, name: str) -> Optional[str]:
        p = os.path.join(self.inc, *name.split("/"))
        return p if os.path.isfile(p) else None

    def _index(self):
        if self._idx is not None:
            return
        idx: Set[bytes] = set()
        for d, _, files in os.walk(self.inc):
            for fn in files:
                p = os.path.join(d, fn)
                if os.path.getsize(p) > 4_000_000:
                    continue
                try:
                    with open(p, "rb") as fh:
                        for ident in _IDENT.findall(fh.read()):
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
    """Re-grade findings in place. Returns how many were changed."""
    changed = 0
    for f in findings:
        r = f.rule
        if f.guarded:
            continue
        if r.sdp_header:
            hdr = _matched_header(f) if r.sdp_header == "__match__" or r.kind == "include" else r.sdp_header
            if not hdr:
                continue
            where = sdp.header(hdr)
            if where:
                if f.severity != "info":
                    f.notes.append(f"<{hdr}> IS present in your SDP: availability confirmed; "
                                   f"verify the semantics match.")
                    f.severity = "info"; changed += 1
            else:
                f.notes.append(f"<{hdr}> is NOT in your SDP ({sdp.inc}): confirmed missing.")
                if f.severity != "error":
                    f.severity = "error"; changed += 1
        elif r.sdp_symbols:
            syms = [re.sub(r"\s*\($", "", f.match)] if r.sdp_symbols == ["__match__"] else r.sdp_symbols
            if r.kind == "call":
                syms = [re.sub(r"\s*\($", "", f.match)]
            found = [(s, sdp.symbol(s)) for s in syms]
            hits = [(s, w) for s, w in found if w]
            if hits:
                s, w = hits[0]
                f.notes.append(f"'{s}' is declared in your SDP ({w}): available; verify semantics.")
                if f.severity != "info":
                    f.severity = "info"; changed += 1
            else:
                f.notes.append(f"'{syms[0]}' is not declared anywhere in your SDP headers: confirmed missing.")
                if f.severity != "error":
                    f.severity = "error"; changed += 1
    return changed
