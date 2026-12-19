"""What may leave this machine, and what a returned reply contains. Local checks only.

Two tiers. A secret shape is refused in every policy. The softer shapes (an email
address, a local path, a link, a long number) are refused in the strict policy
and listed as notes in the open policy, so the person sees them in the preview
before they authorize a launch.

A finished reply is never thrown away. It is stored and marked with what it holds.
"""

import json
import re

from .paths import ROOT


def file():
    return ROOT / "settings.json"


# A credential needs a value. The word "token" alone is not one.
SECRET = re.compile(
    r"(?<![A-Za-z0-9_-])(?:sk-|ghp_|gho_|ghs_|ghu_|hf_|xox[abp]-|AKIA|AIza)[\w-]{9,}"
    r"|-----BEGIN |BEGIN [A-Z ]*PRIVATE KEY"
    r"|\b(?:token|password|passwd|passphrase|api[_-]?key|access[_-]?key|bearer|secret)\b\s*[:=]\s*[\"']?[^\s\"']{6,}",
    re.I,
)
SOFT = {
    "address": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    "path": re.compile(r"\b[A-Za-z]:[\\/]|/Users/|/home/|\\\\[\w.-]+\\|file:", re.I),
    "link": re.compile(r"https?://", re.I),
    "long-number": re.compile(r"\d{9,}"),
}
CONTROL = re.compile(r"\x00|[\x01-\x08\x0b-\x1f]")
# Long identifiers in a bibliographic position are not personal numbers.
DOI = re.compile(r"(?i)(?<![\w/])(10\.\d{4,6}/)\S{4,60}")
REPLY_LIMIT = 400000

NOTES = []  # Soft findings of the current tool call. bridge.dispatch resets and reports them.


def settings():
    try:
        value = json.loads(file().read_text("utf8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def policy():
    return "open" if settings().get("clearance") == "open" else "strict"


def cap(n):
    """Size limit for one piece of outgoing text. Short labels keep their limit."""
    return n if n < 1000 or policy() == "strict" else n * 3


def kinds(text):
    probe = DOI.sub(r"\1DOI", text)
    return [k for k, rx in SOFT.items() if rx.search(probe)]


def outbound(text, n, what="text"):
    """Return the stripped text or raise. Never changes the content."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Empty " + what + ".")
    limit = cap(n)
    if len(text.strip()) > limit:
        raise ValueError(f"Shorten this {what} to {limit} characters, or pass the bulk as files.")
    body = text.replace("\r", "")
    if CONTROL.search(body):
        raise ValueError("Remove control characters from this " + what + ".")
    if SECRET.search(body):
        raise ValueError("This " + what + " holds something shaped like a credential. Remove it.")
    found = kinds(body)
    if found and policy() == "strict":
        raise ValueError(
            "Strict clearance: this "
            + what
            + " holds "
            + ", ".join(found)
            + ". Remove it, or ask the person whether to open clearance."
        )
    for k in found:
        note = what + ": " + k
        if note not in NOTES:
            NOTES.append(note)
    return text.strip()


def soften(text, n, what="brief"):
    """Free-form background. Strict clearance masks the softer shapes and says so. A secret is still refused."""
    if policy() == "open":
        return outbound(text, n, what)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Empty " + what + ".")
    if len(text.strip()) > n:
        raise ValueError(f"Shorten this {what} to {n} characters, or pass the bulk as files.")
    body = text.replace("\r", "")
    if CONTROL.search(body):
        raise ValueError("Remove control characters from this " + what + ".")
    if SECRET.search(body):
        raise ValueError("This " + what + " holds something shaped like a credential. Remove it.")
    found = kinds(body)
    if found:
        NOTES.append(what + ": masked " + ", ".join(found) + " under strict clearance")
        body = scrub(body)
    return body.strip()


def inbound(text):
    """Flags for a returned reply or file. Never rejects a non-empty reply."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Empty reply")
    flags = kinds(text)
    if SECRET.search(text):
        flags.append("secret-shape")
    text = text.strip()
    if len(text) > REPLY_LIMIT:
        text = text[:REPLY_LIMIT]
        flags.append("truncated")
    return text, flags


def scrub(text):
    """Mask flagged spans before a reply is forwarded to another provider."""
    text = SECRET.sub("[removed]", CONTROL.sub(" ", text.replace("\r", "")))
    if policy() == "strict":
        keep = {}

        def hold(m):
            keep[f"\x00{len(keep)}\x00"] = m.group()
            return f"\x00{len(keep) - 1}\x00"

        text = DOI.sub(hold, text)
        for k in ("address", "long-number"):
            text = SOFT[k].sub("[removed]", text)
        text = re.sub(r"(?i)https?://\S+", "[link]", text)
        text = re.sub(
            r"(?i)(?:\b[A-Za-z]:[\\/]|/Users/|/home/|\\\\[\w.-]+\\|file:)\S*", "[path]", text
        )
        for mark, value in keep.items():
            text = text.replace(mark, value)
    return text
