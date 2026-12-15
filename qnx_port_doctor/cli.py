"""qnx-port-doctor command line.

  qnx-port-doctor scan <project> [--sdp $QNX_TARGET] [--arch x86_64|aarch64le]
                       [--out DIR] [--generate] [--explain ollama|gemini]
                       [--fail-on error|warning|verify] [--exclude DIR ...]
  qnx-port-doctor rules
"""
import argparse
import os
import sys

from . import __version__
from .report import SEV_ORDER, markdown, terminal, to_json, to_sarif
from .rules import RULES
from .scanner import scan


def cmd_scan(a) -> int:
    if not os.path.isdir(a.project):
        print(f"qnx-port-doctor: '{a.project}' is not a directory", file=sys.stderr)
        return 2
    res = scan(a.project, a.exclude, a.vendored)
    sdp_note = "not used (pass --sdp or set QNX_TARGET to resolve 'verify' findings)"
    target = a.sdp or os.environ.get("QNX_TARGET")
    if target and not a.no_sdp:
        from .sdp import SDP, resolve
        try:
            sdp = SDP(target)
            n = resolve(res.findings, sdp)
            st = sdp.stats
            sdp_note = (f"{sdp.target} ({st['checked']} findings checked against the real headers: "
                        f"{st['available']} available, {st['missing']} missing; {n} re-graded)")
        except FileNotFoundError as e:
            sdp_note = f"unavailable: {e}"

    outdir = os.path.abspath(a.out or os.path.join(a.project, "qnx-port-doctor-out"))
    os.makedirs(outdir, exist_ok=True)
    generated = []
    if a.generate:
        from .generate import generate
        gendir = os.path.abspath(a.gen_dir or os.path.join(a.project, "qnx"))
        generated = generate(res, gendir, a.arch)

    ai = None
    if a.explain:
        from .explain import explain
        model = a.model or ("gemini-2.0-flash" if a.explain == "gemini" else "qwen2.5-coder:7b")
        print(f"asking {a.explain}/{model} for explanations ...", file=sys.stderr)
        ai = explain(res.findings, a.explain, model)

    with open(os.path.join(outdir, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(markdown(res, sdp_note, generated, outdir, ai))
    with open(os.path.join(outdir, "report.json"), "w", encoding="utf-8") as fh:
        fh.write(to_json(res, sdp_note))
    with open(os.path.join(outdir, "report.sarif"), "w", encoding="utf-8") as fh:
        fh.write(to_sarif(res))
    from .html_report import to_html
    html_path = os.path.join(outdir, "report.html")
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(to_html(res, sdp_note, generated, ai))

    terminal(res, sdp_note)
    print(f"  reports: {outdir}/report.html (open in a browser) | report.md | report.json | report.sarif")
    if a.open:
        import webbrowser
        webbrowser.open("file://" + os.path.abspath(html_path).replace(os.sep, "/"))
    for p in generated:
        print(f"  generated: {p}")

    if a.fail_on:
        limit = SEV_ORDER.index(a.fail_on)
        if any(SEV_ORDER.index(f.severity) <= limit for f in res.findings):
            return 1
    return 0


def cmd_rules(_a) -> int:
    for r in RULES:
        print(f"{r.id:<22} {r.severity:<8} {r.title}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="qnx-port-doctor",
                                description="Find what blocks a Linux C/C++ project from building on QNX 8.0, "
                                            "and generate the build scaffolding to port it.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="scan a project")
    s.add_argument("project")
    s.add_argument("--sdp", help="QNX_TARGET directory (contains usr/include); default $QNX_TARGET")
    s.add_argument("--no-sdp", action="store_true", help="ignore $QNX_TARGET")
    s.add_argument("--arch", default="x86_64", choices=["x86_64", "aarch64le"])
    s.add_argument("--out", help="output directory (default <project>/qnx-port-doctor-out)")
    s.add_argument("--generate", action="store_true", help="write toolchain/build files + qnx_compat.h")
    s.add_argument("--gen-dir", help="where --generate writes (default <project>/qnx)")
    s.add_argument("--explain", choices=["ollama", "gemini"], help="optional AI explanations")
    s.add_argument("--model", help="model name for --explain")
    s.add_argument("--open", action="store_true", help="open report.html in the browser when done")
    s.add_argument("--fail-on", choices=["error", "warning", "verify"], help="non-zero exit for CI")
    s.add_argument("--exclude", nargs="*", default=[], help="relative dirs to skip (e.g. third_party)")
    s.add_argument("--vendored", action="store_true",
                   help="also scan vendored dirs (external/, third_party/, vendor/, deps/ ...)")
    s.set_defaults(func=cmd_scan)
    r = sub.add_parser("rules", help="list rules")
    r.set_defaults(func=cmd_rules)
    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
