"""Fingerprints: describe a method by what it *does*, not by its obfuscated name.

A fingerprint lists strings the method must contain, plus optional shape
constraints (return type, parameter types, static-ness). Matching scans only
files that contain all the strings, so it is fast on the full app.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from smali import Index, Method


@dataclass
class Fingerprint:
    name: str
    strings: list[str]                       # literal const-string values, all required
    returns: str | None = None               # e.g. "V", "I", "Z", "Lfoo;" (None = any)
    params: list[str] | None = None          # exact list of param descriptors; "L*" = any object
    static: bool | None = None
    extra: Callable[[Method], bool] | None = None
    expect: int | tuple[int, int] = 1        # exact count, or (min, max)
    _hits: list[Method] = field(default_factory=list, repr=False)

    def _shape_ok(self, m: Method) -> bool:
        if self.returns is not None and m.ret != self.returns:
            return False
        if self.static is not None and ("static" in m.flags) != self.static:
            return False
        if self.params is not None:
            got = m.param_types()
            if len(got) != len(self.params):
                return False
            for want, have in zip(self.params, got):
                if want == "L*":
                    if not (have.startswith("L") or have.startswith("[")):
                        return False
                elif want != have:
                    return False
        return True

    def find(self, idx: Index) -> list[Method]:
        cands = None
        for s in self.strings:
            c = idx.string_classes(s)
            cands = set(c) if cands is None else cands & c
        hits = []
        for cls in sorted(cands or []):
            f = idx.file(cls)
            for m in f.methods:
                if not self._shape_ok(m):
                    continue
                ms = m.strings()
                if all(s in ms for s in self.strings) and (self.extra is None or self.extra(m)):
                    hits.append(m)
        lo, hi = (self.expect, self.expect) if isinstance(self.expect, int) else self.expect
        if not (lo <= len(hits) <= hi):
            where = ", ".join(h.ref for h in hits) or "nothing"
            raise FingerprintError(f"{self.name}: expected {self.expect} match(es), got {len(hits)} ({where})")
        self._hits = hits
        return hits


class FingerprintError(Exception):
    pass
