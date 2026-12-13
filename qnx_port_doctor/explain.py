"""Optional AI explanations. The scanner never depends on this.

  --explain ollama   local model via http://localhost:11434 (free, offline)
  --explain gemini   Google Gemini API, key in $GEMINI_API_KEY (free tier)

One request per rule (not per finding), with up to two code snippets, asking for a
concrete QNX 8.0 patch. Output is labelled as unverified in the report.
"""
import json
import os
import urllib.request
from typing import Dict, List

from .report import group
from .scanner import Finding

PROMPT = """You are a QNX Neutrino 8.0 porting expert. A static scan of a C/C++ project found:
rule: {rid} - {title}
recommended fix: {fix}
code:
{snips}
Give a short, concrete answer: (1) why this fails on QNX 8.0, (2) a minimal patch using
#if defined(__QNX__) that keeps Linux working. If unsure an API exists on QNX 8.0, say so."""


def _ollama(prompt: str, model: str) -> str:
    req = urllib.request.Request("http://localhost:11434/api/generate",
                                 data=json.dumps({"model": model, "prompt": prompt, "stream": False}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["response"].strip()


def _gemini(prompt: str, model: str) -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY not set")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    req = urllib.request.Request(url, data=json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["candidates"][0]["content"]["parts"][0]["text"].strip()


def explain(findings: List[Finding], provider: str, model: str, max_rules: int = 8) -> Dict[str, str]:
    call = _ollama if provider == "ollama" else _gemini
    out: Dict[str, str] = {}
    for rid, fs in list(group([f for f in findings if f.severity != "info"]).items())[:max_rules]:
        r = fs[0].rule
        snips = "\n".join(f"{f.path}:{f.line}: {f.snippet}" for f in fs[:2])
        try:
            out[rid] = call(PROMPT.format(rid=rid, title=r.title, fix=r.fix, snips=snips), model)
        except Exception as e:  # network/model problems never break the scan
            out[rid] = f"_(AI explanation unavailable: {e})_"
    return out
