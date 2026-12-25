"""Visitors who may not use Gemini on its free plan: those in the EEA, the UK and Switzerland.

Its terms ask for the paid plan there: https://ai.google.dev/gemini-api/terms
The countries come from the free list of DB-IP (https://db-ip.com, CC BY 4.0), which is not
always right. It is new each month. To use a newer one:

    python -m src.countries dbip-country-lite-2026-12.csv.gz
"""
import csv
import gzip
import ipaddress
import sys
from array import array
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path

from src import config

DATA = Path(__file__).with_name("countries.bin.gz")

BLOCKED = frozenset((
    "AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE "  # EU
    "IS LI NO CH GB "
    "AX GF GP MQ RE YT MF SJ GI GG IM JE "  # parts of them, or close to them, with their own code
    "ZZ"  # not known
).split())


def blocked(address):
    """Whether this visitor may not use the language model. Yes when it cannot be told."""
    if not config.LLM_FREE_PLAN:
        return False
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return True
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    # An address inside the host: SUMMARIQ_PROXIES is wrong, so nobody can be told apart.
    if not ip.is_global:
        return True
    starts, ends = _ranges()[ip.version]
    number = _number(ip)
    place = bisect_right(starts, number) - 1
    return place >= 0 and number <= ends[place]


def _number(ip):
    return int(ip) if ip.version == 4 else int(ip) >> 64  # one home has a whole /64


@lru_cache(maxsize=1)
def _ranges():
    """{4 or 6: (first numbers, last numbers)} of the blocked addresses, in order."""
    with gzip.open(DATA) as f:
        sizes = _array(f.read(16))
        parts = [_array(f.read(8 * size)) for size in (sizes[0], sizes[0], sizes[1], sizes[1])]
    return {4: (parts[0], parts[1]), 6: (parts[2], parts[3])}


def _array(data=b""):
    """Numbers of 8 bytes, the lowest byte first."""
    numbers = array("Q", data)
    if sys.byteorder == "big":
        numbers.byteswap()
    return numbers


def build(source, target=DATA):
    """Keep the blocked ranges of a list with lines such as 1.0.0.0,1.0.0.255,AU."""
    found = {4: (array("Q"), array("Q")), 6: (array("Q"), array("Q"))}
    with gzip.open(source, "rt") as f:
        for first, last, country in csv.reader(f):
            if country not in BLOCKED:
                continue
            first, last = ipaddress.ip_address(first), ipaddress.ip_address(last)
            starts, ends = found[first.version]
            start, end = _number(first), _number(last)
            if ends and start <= ends[-1] + 1:
                ends[-1] = max(ends[-1], end)
            else:
                starts.append(start)
                ends.append(end)
    parts = [array("Q", (len(found[4][0]), len(found[6][0]))), *found[4], *found[6]]
    # Without a name and a time, so that the same list always gives the same file.
    with open(target, "wb") as raw, gzip.GzipFile("", "wb", fileobj=raw, mtime=0) as f:
        for part in parts:
            if sys.byteorder == "big":
                part.byteswap()
            f.write(part.tobytes())
    _ranges.cache_clear()


if __name__ == "__main__":
    build(sys.argv[1])
    print({f"IPv{version}": len(starts) for version, (starts, _) in _ranges().items()})
