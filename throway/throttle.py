"""throway/throttle.py — brake for guessing passphrases and tokens (1.86.0).

The global limit (100 requests/min/IP) allows 144,000 guesses a day. Here only
failed logins count: per network, and per account across all networks. A
success takes back its own attempt only — otherwise an attacker could reset the
counter with an account of their own. In memory, per process.

Interface: net_key(ip), attempt(area, ip, account) -> seconds to wait (0 = go),
forgive(area, ip, account) after a success.
"""
import ipaddress
import os
import threading
import time


def _env(name, default):
    try:
        return max(1, int(os.environ.get(name, "") or default))
    except ValueError:
        return default


WINDOW = 900
PER_NET = _env("THROWAWAY_LOGIN_FAILS_PER_IP", 10)
# High on purpose: a low value would let anyone lock a stranger out. A password
# reset signs in without passing here.
PER_ACCOUNT = _env("THROWAWAY_LOGIN_FAILS_PER_ACCOUNT", 50)
_MAX_KEYS = 20000

_lock = threading.Lock()
_fails = {}


def net_key(ip):
    """One client = one IPv4 address or one IPv6 /64 (a single line owns 2^64)."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if a.version == 4:
        return ip
    if a.ipv4_mapped:
        return str(a.ipv4_mapped)
    return str(ipaddress.ip_network((a, 64), strict=False))


def _keys(area, ip, account):
    out = [((area, "net", net_key(ip)), PER_NET)]
    if account:
        out.append(((area, "account", str(account)[:320]), PER_ACCOUNT))
    return out


def attempt(area, ip, account=None):
    """Count an attempt BEFORE it is checked (parallel guesses count too).
    Returns 0 to go ahead, or the seconds to wait."""
    now = time.time()
    with _lock:
        if len(_fails) > _MAX_KEYS:
            for k in [k for k, ts in _fails.items() if ts[-1] <= now - WINDOW]:
                del _fails[k]
        keys = _keys(area, ip, account)
        for key, limit in keys:
            ts = _fails[key] = [t for t in _fails.get(key, ()) if t > now - WINDOW]
            if not ts:
                del _fails[key]
            elif len(ts) >= limit:
                return int(ts[0] + WINDOW - now) + 1
        for key, _ in keys:
            _fails.setdefault(key, []).append(now)
    return 0


def forgive(area, ip, account=None):
    """The attempt succeeded: it was no guess."""
    with _lock:
        for key, _ in _keys(area, ip, account):
            if _fails.get(key):
                _fails[key].pop()
                if not _fails[key]:
                    del _fails[key]
