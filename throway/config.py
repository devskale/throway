"""config — every number an operator may want to change (1.99.9).

Narrow interface:
  - number(name, default, lo=None) -> the environment variable, else default
  - flag(name, default) -> the same for on/off
  - span(seconds) -> "14 days", short(seconds) -> "14d": for texts, so that no
    text states a number of its own
  - table() -> what is set right now; python store.py --config prints it

Values may carry a unit: 90s, 15m, 4h, 14d or 500kb, 5mb, 2gb. A value that
makes no sense is reported and the default stays, the service starts anyway.
Secrets do not belong here, the table shows everything.
"""
import os
import re
import sys

_UNITS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3}
_SEEN = {}


def _parse(raw):
    m = re.fullmatch(r"(\d+)\s*([a-z]*)", raw.strip().lower().replace("_", ""))
    return int(m.group(1)) * _UNITS[m.group(2)] if m and m.group(2) in _UNITS else None


def number(name, default, lo=None):
    raw = os.environ.get(name) or ""
    val = _parse(raw) if raw.strip() else default
    if val is None:
        print(f"config: {name}={raw!r} is not a number, using {default}", file=sys.stderr)
        val = default
    if lo is not None:
        val = max(lo, val)
    _SEEN[name] = (val, default)
    return val


def flag(name, default):
    raw = (os.environ.get(name) or "").strip().lower()
    val = default if not raw else raw not in ("0", "false", "no", "off")
    _SEEN[name] = (val, default)
    return val


def table():
    return "\n".join(f"{'*' if v != d else ' '} {n} = {v}" + (f"   (default {d})" if v != d else "")
                     for n, (v, d) in sorted(_SEEN.items()))


def _largest(seconds):
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if seconds >= size and seconds % size == 0 and not (unit == "day" and seconds == size):
            return seconds // size, unit
    return seconds, "second"


def span(seconds):
    n, unit = _largest(int(seconds))
    return f"{n} {unit}{'' if n == 1 else 's'}"


def short(seconds):
    n, unit = _largest(int(seconds))
    return f"{n}{unit[0]}"


# --- lifetimes: default, what anyone may choose, what an account may choose ---
TTL_HOURS = number("THROWAWAY_TTL_HOURS", 4, lo=0)
FILE_MIN_TTL = number("THROWAWAY_FILE_MIN_TTL", 60, lo=1)
FILE_MAX_TTL = number("THROWAWAY_FILE_MAX_TTL", TTL_HOURS * 3600, lo=FILE_MIN_TTL)
FILE_ACCOUNT_MAX_TTL = number("THROWAWAY_FILE_ACCOUNT_MAX_TTL", 14 * 86400, lo=FILE_MAX_TTL)
DIR_MIN_AGE = number("THROWAWAY_DIR_MIN_AGE", 60, lo=1)
DIR_MAX_AGE = number("THROWAWAY_DIR_MAX_AGE", 14 * 86400, lo=DIR_MIN_AGE)
DIR_DEFAULT_AGE = min(number("THROWAWAY_DIR_DEFAULT_AGE", 14 * 86400, lo=DIR_MIN_AGE), DIR_MAX_AGE)
DIR_ABS_MAX = number("THROWAWAY_DIR_ABS_MAX", 30 * 86400, lo=DIR_MAX_AGE)
VIEWS_MAX = number("THROWAWAY_VIEWS_MAX", 100, lo=1)             # a link can end after this many views
NOTE_ONCE = flag("THROWAWAY_NOTE_ONCE", True)                    # a private note is gone after one view
TTL_CHOICES = [c for c in (os.environ.get("THROWAWAY_TTL_CHOICES") or "10m,1h,4h,24h,7d,14d").replace(" ", "").split(",") if _parse(c)]

PUBLIC_POOL = number("THROWAWAY_PUBLIC_POOL_BYTES", 2 * 1024 ** 3)   # public uploads kept forever; 0 = off
FOREVER = 200_000_000_000                                        # ttl=forever in seconds, far beyond every cap


def endless(expires):
    return expires is not None and expires >= FOREVER


# --- sessions and mails ---
SESSION_TTL = number("THROWAWAY_SESSION_TTL", 7 * 86400, lo=60)
MAIL_LINK_TTL = number("THROWAWAY_MAIL_LINK_TTL", 30 * 60, lo=60)
LOGIN_WINDOW = number("THROWAWAY_LOGIN_WINDOW", 15 * 60, lo=1)

# --- pages ---
LINKS_MAX = number("THROWAWAY_LINKS_MAX", 250, lo=1)             # entries in a list of links
COPIES_MAX = number("THROWAWAY_COPIES_MAX", 20, lo=1)            # addresses copied at once
TEXT_PAGE_MAX = number("THROWAWAY_TEXT_PAGE_BYTES", 1_000_000)   # bigger text opens as the bare file
WARN_SECONDS = number("THROWAWAY_WARN_SECONDS", 3, lo=1)         # countdown in front of anonymous HTML
WARN_DAYS = number("THROWAWAY_WARN_DAYS", 7)                     # then the warning comes again
FETCH_DEADLINE = number("THROWAWAY_FETCH_DEADLINE", 30, lo=1)    # seconds to fetch a page for ?url=
