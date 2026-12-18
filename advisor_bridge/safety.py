"""Conservative text checks. These cannot identify every sensitive input."""

import re

BAD = re.compile(
    r"@|(?:[A-Z]:[\\/]|/Users/|/home/|\\\\|file:)|(?:token|password|api[_-]?key|bearer|secret)\s*[:= ]|(?:sk-|ghp_|hf_)[\w-]{9,}|\d{9,}|BEGIN .*PRIVATE KEY",
    re.I,
)


class ReviewRejected(ValueError):
    """Non-content reason safe to include in a receipt."""

    def __init__(self, reason):
        self.reason = reason
        super().__init__("Empty, oversized or suspicious reply")


def validate(value):
    if not isinstance(value, str) or not value.strip():
        raise ReviewRejected("empty")
    if len(value) > 17000:
        raise ReviewRejected("oversize")
    # Only remove the syntactic collision in the inspection copy. Keep scanning
    # the entire address, including its path/query. Outgoing BAD stays intact.
    probe = re.sub(r"(?i)\bhttps?://(?=[a-z0-9])", "URL ", value)
    probe = re.sub(r"(?i)\bprofile:(?=\s)", "profile ", probe)
    # Long identifiers only in unambiguous bibliographic position, with a
    # bounded suffix. Never excuse bare numbers, local paths or secret markers.
    probe = re.sub(r"(?i)(?<![\w/])(10\.\d{4,6}/)\d{9,20}(?=$|[\s.,;)])", r"\1DOI", probe)
    probe = re.sub(r"(?i)(?<=doi\.org/)(10\.\d{4,6}/)\d{9,20}(?=$|[\s.,;)])", r"\1DOI", probe)
    hit = BAD.search(probe)
    if hit:
        tag = hit.group()
        reason = (
            "address"
            if tag == "@"
            else "long-number"
            if tag.isdigit()
            else "path"
            if any(c in tag for c in ("/", "\\", ":")) and len(tag) <= 7
            else "sensitive-pattern"
        )
        raise ReviewRejected(reason)
    return value.strip()
