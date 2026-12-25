"""Count the new papers and the reviews of each visitor. In memory only: no address is ever stored."""
import ipaddress
import threading
from collections import Counter
from datetime import date

from src import config

HEADER = "X-SummarIQ-Visitor"  # set by deployment.web, never by the visitor

_lock = threading.Lock()
_day = None
_used = Counter()


def take_slot(address, limit=None, kind=""):
    """Count one new paper, or something else. False when today's limit is already reached."""
    global _day
    visitor = network(address) + kind
    limit = config.VISITOR_LIMIT if limit is None else limit
    with _lock:
        if _day != date.today():
            _day = date.today()
            _used.clear()
        if _used[visitor] >= limit:
            return False
        _used[visitor] += 1
        return True


def give_back(address, kind=""):
    """Take back what was counted, because it failed."""
    visitor = network(address) + kind
    with _lock:
        if _used[visitor] > 0:  # zero when a new day has started
            _used[visitor] -= 1


def network(address):
    """One home has a whole /64 of IPv6 addresses."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if ip.version == 4:
        return str(ip)
    if ip.ipv4_mapped:  # ::ffff:192.0.2.1, from servers that take both kinds
        return str(ip.ipv4_mapped)
    return str(ipaddress.ip_network((ip, 64), strict=False))


def address(peer, forwarded, proxies):
    """The address of a visitor behind `proxies` proxies.

    Each proxy adds the address it was called from to the end of X-Forwarded-For.
    What stands before that comes from the visitor and can be made up.
    """
    entries = [entry.strip() for entry in (forwarded or "").split(",") if entry.strip()]
    if proxies and len(entries) >= proxies:
        return entries[-proxies]
    return peer
