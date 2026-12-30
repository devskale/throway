"""throway/htmlscan.py — linear-time tag lookup in untrusted HTML (1.85.1).

`<tag[^>]*…>` patterns go quadratic on input like `<meta <meta <meta …`: every
start scans to the end again, and `re` holds the GIL meanwhile — one 200 KB
upload froze the whole service. These helpers visit each byte once.

Rule: never run a pattern with an unbounded `[^x]*` in the middle over an
upload; cut out the tag here first, then look inside it with `attr`.
Works on str and bytes alike.
"""
import re

_ATTR = r"""(?<![\w-])%s\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))"""


def _pat(src, like):
    return re.compile(src.encode() if isinstance(like, bytes) else src, re.I)


def tags(name, doc):
    """The attribute text of every `<name …`, closed or not."""
    for m in _pat(r"<%s\b([^>]*)" % name, doc).finditer(doc):
        yield m.group(1)


def first_tag_end(name, doc):
    """Offset right after the first complete `<name …>`, or None."""
    m = _pat(r"<%s\b[^>]*" % name, doc).search(doc)
    return m.end() + 1 if m and m.end() < len(doc) else None


def attr(name, tag):
    """The value of one attribute inside tag text from tags(), or None."""
    m = _pat(_ATTR % name, tag).search(tag)
    return next((g for g in m.groups() if g is not None), None) if m else None
