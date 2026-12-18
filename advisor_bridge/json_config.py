"""Minimal edits to JSON / JSON-with-comments MCP settings, preserving unrelated text."""

import json
import re

_TOKENS = re.compile(r'"(?:\\.|[^"\\])*"|//[^\r\n]*|/\*[\s\S]*?\*/')


def mask(text):
    return _TOKENS.sub(
        lambda m: m.group() if m.group().startswith('"') else " " * len(m.group()), text
    )


def unique(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("duplicate JSON key")
    return values


def parse(text):
    # Removing comments and trailing commas preserves byte-independent character offsets.
    return json.loads(re.sub(r",(?=\s*[}\]])", " ", mask(text)), object_pairs_hook=unique)


def locate(text, start, key):
    d = json.JSONDecoder()
    current = start + 1
    while current < len(text):
        m = re.compile(r"\s*").match(text, current)
        pos = m.end()
        if text[pos] == "}":
            return None
        name, end = d.raw_decode(text, pos)
        val = re.compile(r"\s*:\s*").match(text, end).end()
        end = d.raw_decode(text, val)[1]
        if name == key:
            return pos, val, end
        current = re.compile(r"\s*,?\s*").match(text, end).end()
    return None


def update(text, path, entry, remove=False):
    text = text or "{}"
    source = parse(text)
    clean = re.sub(r",(?=\s*[}\]])", " ", mask(text))
    index = len(clean) - len(clean.lstrip())
    node = source
    for depth, name in enumerate(path):
        if not isinstance(node, dict):
            raise ValueError("expected an object")
        found = locate(clean, index, name)
        if not found:
            if remove:
                return text
            content = entry
            for k in reversed(path[depth + 1 :]):
                content = {k: content}
            indent = "  " * (depth + 1)
            insert = (
                "\n"
                + indent
                + json.dumps(name)
                + ": "
                + json.dumps(content, ensure_ascii=False)
                + ("," if node else "")
                + "\n"
            )
            changed = text[: index + 1] + insert + text[index + 1 :]
            node[name] = content
            break
        pos, val, end = found
        if depth < len(path) - 1:
            node = node[name]
            index = val
            continue
        if not remove:
            if node[name] == entry:
                return text
            changed = text[:val] + json.dumps(entry, ensure_ascii=False) + text[end:]
            node[name] = entry
        else:
            # Remove just one neighboring comma. A trailing JSONC comma is allowed.
            following = re.compile(r"\s*,").match(mask(text), end)
            if following:
                end = following.end()
            elif clean[:pos].rstrip().endswith(","):
                pos = len(clean[:pos].rstrip()) - 1
            changed = text[:pos] + text[end:]
            del node[name]
    if parse(changed) != source:
        raise ValueError("unrelated JSON configuration changed")
    return changed
