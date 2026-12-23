"""Pure-stdlib SKILL.md frontmatter parser and SLM block extractor.

Supports the subset of YAML used by Agent Skills (agentskills.io):
  - top-level `key: value` strings, ints, booleans
  - folded/literal block scalars (`>` or `|`, optional chomping `>-`, `|-`)
  - nested `metadata:` mapping with scalars, inline lists `[a, b]`,
    and `- item` block lists

Stdlib-only, Python 3.6.8+. Vendored from spec2si-flowkit via sync.py.
"""
import re

from skills import SLM_HEADING

_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)


def _strip_quotes(val):
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1]
    return val


def _strip_inline_comment(val):
    in_s = False
    in_d = False
    for i, ch in enumerate(val):
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif ch == "#" and not in_s and not in_d:
            if i == 0 or val[i - 1].isspace():
                return val[:i].rstrip()
    return val


def _parse_scalar(raw):
    text = _strip_inline_comment(raw).strip()
    if text == "":
        return ""
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(part) for part in _split_inline_list(inner)]
    if (text.startswith('"') and text.endswith('"')) or (
        text.startswith("'") and text.endswith("'")
    ):
        return text[1:-1]
    low = text.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "none", "~"):
        return None
    if re.match(r"^-?[0-9]+$", text):
        try:
            return int(text)
        except ValueError:
            return text
    if re.match(r"^-?[0-9]+\.[0-9]+$", text):
        try:
            return float(text)
        except ValueError:
            return text
    return text


def _split_inline_list(inner):
    parts = []
    buf = []
    in_s = False
    in_d = False
    for ch in inner:
        if ch == "'" and not in_d:
            in_s = not in_s
            buf.append(ch)
        elif ch == '"' and not in_s:
            in_d = not in_d
            buf.append(ch)
        elif ch == "," and not in_s and not in_d:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _consume_block_scalar(lines, start_idx, base_indent, style):
    chunks = []
    idx = start_idx
    while idx < len(lines):
        line = lines[idx]
        stripped = line.strip()
        if stripped == "":
            chunks.append("")
            idx += 1
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent <= base_indent:
            break
        chunks.append(line.strip() if style.startswith(">") else line[base_indent + 2 :].rstrip())
        idx += 1
    while chunks and chunks[-1] == "":
        chunks.pop()
    if style.startswith(">"):
        paras = []
        cur = []
        for item in chunks:
            if item == "":
                if cur:
                    paras.append(" ".join(cur))
                    cur = []
            else:
                cur.append(item)
        if cur:
            paras.append(" ".join(cur))
        return "\n\n".join(paras), idx
    return "\n".join(chunks), idx


def _parse_mapping(lines, start_idx=0, base_indent=0):
    out = {}
    idx = start_idx
    while idx < len(lines):
        line = lines[idx]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent < base_indent:
            break
        if indent > base_indent:
            raise ValueError("unexpected indentation on line %d: %r" % (idx + 1, line))
        if stripped.startswith("- "):
            break
        if ":" not in stripped:
            raise ValueError("expected key: value on line %d: %r" % (idx + 1, line))
        key, rest = stripped.split(":", 1)
        key = key.strip()
        if not key:
            raise ValueError("empty key on line %d" % (idx + 1))
        rest_clean = rest.strip()
        if rest_clean in (">", ">-", "|", "|-"):
            val, idx = _consume_block_scalar(lines, idx + 1, indent, rest_clean)
            out[key] = val
            continue
        if rest_clean == "":
            # Peek ahead for nested mapping or block list.
            peek = idx + 1
            while peek < len(lines) and (
                lines[peek].strip() == "" or lines[peek].strip().startswith("#")
            ):
                peek += 1
            if peek >= len(lines):
                out[key] = ""
                idx = peek
                continue
            next_line = lines[peek]
            next_indent = len(next_line) - len(next_line.lstrip(" "))
            if next_indent <= indent:
                out[key] = ""
                idx = peek
                continue
            if next_line.strip().startswith("- "):
                items = []
                idx = peek
                while idx < len(lines):
                    cur = lines[idx]
                    cur_s = cur.strip()
                    if not cur_s or cur_s.startswith("#"):
                        idx += 1
                        continue
                    cur_i = len(cur) - len(cur.lstrip(" "))
                    if cur_i < next_indent:
                        break
                    if cur_i != next_indent or not cur_s.startswith("- "):
                        raise ValueError("invalid list item on line %d: %r" % (idx + 1, cur))
                    items.append(_parse_scalar(cur_s[2:]))
                    idx += 1
                out[key] = items
                continue
            nested, idx = _parse_mapping(lines, peek, next_indent)
            out[key] = nested
            continue
        out[key] = _parse_scalar(rest)
        idx += 1
    return out, idx


def parse_skill_md(text):
    """Parse a SKILL.md string into (meta_dict, body_str).

    Raises ValueError if frontmatter is missing, unclosed, or malformed.
    """
    m = _FRONTMATTER_RE.match(text)
    if not m:
        raise ValueError("missing or unclosed YAML frontmatter (--- ... ---)")
    lines = m.group(1).splitlines()
    meta, _ = _parse_mapping(lines, 0, 0)
    body = text[m.end() :]
    return meta, body


def extract_slm_block(body):
    """Return the content of the `## Compact Invariants (SLM)` section, or ''."""
    lines = body.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip() == SLM_HEADING:
            start = i + 1
            break
    if start is None:
        return ""
    out = []
    for line in lines[start:]:
        if line.startswith("## "):
            break
        out.append(line)
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out)


def estimate_tokens(text):
    """Deterministic coarse token estimate (0 for empty, ~4 chars/token)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)
