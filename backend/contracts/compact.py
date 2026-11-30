"""Archived versions kept once in memory where they repeat themselves.

A plan is written as a new version many times a day, and each version mostly repeats the one before it (the recovery plan's
crew_actions grow by the same entries version after version). Every version is kept in a few places for the day (the agent's
own list of versions, the shared store, the audit trail), so a live session grew to more than a gigabyte by the evening.

Pool.copy(value, group) is a deep copy, and Pool.serial(value, group) is backend.execution.copilot.serial, except that an
entry made only of plain values (a dict whose keys and values are all str/int/float/bool/None) that is equal to one already
kept -- in the version before in the same group, or earlier in this one -- is that same object. Values, types and key order
are exactly what deepcopy / serial give; only identical entries are no longer separate objects. Use it ONLY for archived
versions that nothing changes in place (a reader that wants to change one copies it first: fresh_copy).
"""
from copy import deepcopy
from datetime import datetime

PLAIN = (str, int, float, bool, type(None))
_MISSING = object()


def _plain(v):
    return type(v) in PLAIN


def _key(d):
    # the type is part of the key (True and 1 are equal in Python, but not the same value here); floats by repr (-0.0, nan)
    return tuple((type(k), repr(k) if type(k) is float else k, type(v), repr(v) if type(v) is float else v)
                 for k, v in d.items())


class Pool:
    def __init__(self):
        self._last = {}                  # group -> the plain entries of the last version kept in that group

    def __deepcopy__(self, memo):        # a cache, not state: an agent's memory snapshot shares it
        return self

    def _share(self, d, now, last):
        if not all(_plain(k) and _plain(v) for k, v in d.items()):
            return d
        k = _key(d)
        found = now.get(k, _MISSING)
        if found is _MISSING:
            found = last.get(k, _MISSING)
            if found is _MISSING:
                found = d
            now[k] = found
        return found

    def copy(self, value, group=None):
        now, last = {}, self._last.get(group, {})

        def walk(v):
            t = type(v)
            if t in PLAIN:
                return v
            if t is dict:
                return self._share({walk(k): walk(x) for k, x in v.items()}, now, last)
            if t is list:
                return [walk(x) for x in v]
            if t is tuple:
                return tuple(walk(x) for x in v)
            return deepcopy(v)
        out = walk(value)
        self._last[group] = now
        return out

    def serial(self, value, group=None):
        now, last = {}, self._last.get(group, {})

        def walk(v):
            if isinstance(v, datetime):
                return v.isoformat()
            if isinstance(v, dict):
                return self._share({str(k): walk(x) for k, x in v.items()}, now, last)
            if isinstance(v, (tuple, list, set)):
                return [walk(x) for x in v]
            return v
        out = walk(value)
        self._last[group] = now
        return out


def fresh_copy(value):
    """A deep copy in which no entry is shared (for changing a copy of an archived version in place)."""
    t = type(value)
    if t in PLAIN:
        return value
    if t is dict:
        return {fresh_copy(k): fresh_copy(v) for k, v in value.items()}
    if t is list:
        return [fresh_copy(v) for v in value]
    if t is tuple:
        return tuple(fresh_copy(v) for v in value)
    return deepcopy(value)
