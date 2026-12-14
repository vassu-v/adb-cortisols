"""Minimal smali model for fingerprint-based patching.

Works on an apktool-decoded directory (smali/, smali_classes2/, ...). Files
are only parsed when something asks for them; a one-pass string index makes
"which methods use string X" queries cheap even on YouTube's ~7 dex files.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

METHOD_RE = re.compile(r"^\.method (?P<flags>(?:[\w-]+ )*)(?P<name>[^\s(]+)\((?P<params>[^)]*)\)(?P<ret>\S+)$")
CONST_STRING_RE = re.compile(r'^\s*const-string(?:/jumbo)? [vp]\d+, "(.*)"$')
INVOKE_RE = re.compile(r"^\s*invoke-[\w/-]+ \{[^}]*\}, (L[^;]+;)->([^(]+)\(([^)]*)\)(\S+)$")


def unescape(s: str) -> str:
    """Decode a smali string literal body (the text between the quotes)."""
    if "\\" not in s:
        return s
    return s.encode("latin-1", "backslashreplace").decode("unicode_escape")


@dataclass
class Method:
    file: "SmaliFile"
    start: int            # index of the ".method" line
    end: int              # index of the ".end method" line
    flags: list[str]
    name: str
    params: str           # raw descriptor list, e.g. "ILjava/lang/String;"
    ret: str

    @property
    def cls(self) -> str:
        return self.file.cls

    @property
    def ref(self) -> str:
        return f"{self.cls}->{self.name}({self.params}){self.ret}"

    @property
    def body(self) -> list[str]:
        return self.file.lines[self.start + 1:self.end]

    def strings(self) -> list[str]:
        out = []
        for ln in self.body:
            m = CONST_STRING_RE.match(ln)
            if m:
                out.append(unescape(m.group(1)))
        return out

    def invokes(self) -> list[tuple[str, str, str, str]]:
        out = []
        for ln in self.body:
            m = INVOKE_RE.match(ln)
            if m:
                out.append(m.groups())
        return out

    def opcodes(self) -> list[str]:
        ops = []
        for ln in self.body:
            s = ln.strip()
            if s and not s.startswith((".", ":", "#")):
                ops.append(s.split(" ", 1)[0])
        return ops

    def param_types(self) -> list[str]:
        return re.findall(r"\[*(?:L[^;]+;|[ZBSCIJFDV])", self.params)

    # ---- editing -------------------------------------------------------
    def _locals_index(self) -> int | None:
        for i in range(self.start + 1, self.end):
            if self.file.lines[i].strip().startswith((".locals", ".registers")):
                return i
        return None

    def ensure_locals(self, n: int) -> None:
        """Make sure at least n local registers (v0..v{n-1}) exist."""
        i = self._locals_index()
        if i is None:
            raise PatchError(f"{self.ref}: abstract/native method has no body")
        kind, val = self.file.lines[i].split()
        val = int(val, 0)
        if kind == ".locals" and val < n:
            self.file.lines[i] = f"    .locals {n}"
            self.file.dirty = True
        elif kind == ".registers":
            raise PatchError(f"{self.ref}: .registers form not supported")

    def first_code_index(self) -> int:
        """Line index where the first real instruction (or label) sits."""
        lines = self.file.lines
        in_annotation = False
        for i in range(self.start + 1, self.end):
            s = lines[i].strip()
            if in_annotation:
                in_annotation = not s.startswith(".end annotation")
                continue
            if s.startswith(".annotation"):
                in_annotation = True
                continue
            if not s or s.startswith(("#", ".locals", ".registers", ".param", ".end param")):
                continue
            return i
        return self.end

    def insert_at_start(self, code: str) -> None:
        idx = self.first_code_index()
        new = ["    " + ln.strip() for ln in code.strip().splitlines()]
        self.file.lines[idx:idx] = new + [""]
        self.file.dirty = True
        self.file.reindex()

    def replace_body(self, code: str, locals_: int = 0) -> None:
        """Throw the whole body away and use `code` instead."""
        lines = self.file.lines
        header = lines[self.start]
        new = [header, f"    .locals {locals_}", ""] + ["    " + ln.strip() for ln in code.strip().splitlines()]
        lines[self.start:self.end] = new
        self.file.dirty = True
        self.file.reindex()


class PatchError(Exception):
    pass


@dataclass
class SmaliFile:
    path: str
    lines: list[str]
    cls: str = ""
    super: str = ""
    dirty: bool = False
    methods: list[Method] = field(default_factory=list)

    @classmethod
    def load(cls, path: str) -> "SmaliFile":
        with open(path, encoding="utf-8") as f:
            sf = cls(path, f.read().split("\n"))
        sf.reindex()
        return sf

    def reindex(self) -> None:
        self.methods = []
        start = None
        m = None
        for i, ln in enumerate(self.lines):
            if ln.startswith(".class "):
                self.cls = ln.split()[-1]
            elif ln.startswith(".super "):
                self.super = ln.split()[-1]
            elif ln.startswith(".method "):
                m = METHOD_RE.match(ln.strip())
                start = i
            elif ln.startswith(".end method") and start is not None:
                if not m:
                    raise PatchError(f"cannot parse method header: {self.lines[start]}")
                self.methods.append(Method(self, start, i, m.group("flags").split(),
                                           m.group("name"), m.group("params"), m.group("ret")))
                start = None

    def save(self) -> None:
        if self.dirty:
            with open(self.path, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(self.lines))
            self.dirty = False


class Index:
    """All smali under an apktool output dir, loaded lazily."""

    def __init__(self, root: str):
        self.root = root
        self.dirs = sorted(d for d in os.listdir(root) if d == "smali" or d.startswith("smali_classes"))
        self.paths: dict[str, str] = {}      # class descriptor -> file path
        self.touched_dirs: set[str] = set()  # smali dirs with patched or added classes
        for d in self.dirs:
            base = os.path.join(root, d)
            for dp, _, fs in os.walk(base):
                for f in fs:
                    if f.endswith(".smali"):
                        rel = os.path.relpath(os.path.join(dp, f), base)[:-6].replace(os.sep, "/")
                        self.paths.setdefault(f"L{rel};", os.path.join(dp, f))
        self._files: dict[str, SmaliFile] = {}

    def file(self, cls: str) -> SmaliFile | None:
        if cls not in self._files:
            p = self.paths.get(cls)
            if not p:
                return None
            self._files[cls] = SmaliFile.load(p)
        return self._files[cls]

    def files_containing(self, needles: list[str]) -> dict[str, list[str]]:
        """Raw substring scan: needle -> class descriptors whose file contains it."""
        found: dict[str, list[str]] = {n: [] for n in needles}
        for cls, p in self.paths.items():
            with open(p, encoding="utf-8", errors="replace") as f:
                text = f.read()
            for n in needles:
                if n in text:
                    found[n].append(cls)
        return found

    def string_classes(self, value: str) -> set[str]:
        """Classes with a const-string exactly equal to `value` (one-pass index)."""
        if not hasattr(self, "_strings"):
            self._strings: dict[str, set[str]] = {}
            for cls, p in self.paths.items():
                with open(p, encoding="utf-8", errors="replace") as f:
                    for ln in f:
                        if "const-string" in ln:
                            m = CONST_STRING_RE.match(ln.rstrip("\n"))
                            if m:
                                self._strings.setdefault(unescape(m.group(1)), set()).add(cls)
        return self._strings.get(value, set())

    def all_strings(self) -> list[str]:
        self.string_classes("")
        return list(self._strings)

    def add_class(self, smali_text: str) -> SmaliFile:
        """Drop a new class into the last smali dir (our own helper code)."""
        cls = re.search(r"^\.class .*?(L\S+;)$", smali_text, re.M).group(1)
        d = os.path.join(self.root, self.dirs[-1], *cls[1:-1].split("/")) + ".smali"
        os.makedirs(os.path.dirname(d), exist_ok=True)
        with open(d, "w", encoding="utf-8", newline="\n") as f:
            f.write(smali_text)
        self.paths[cls] = d
        self._files.pop(cls, None)
        self.touched_dirs.add(self.dirs[-1])
        return self.file(cls)

    def save_all(self) -> int:
        n = 0
        for f in self._files.values():
            if f.dirty:
                f.save()
                self.touched_dirs.add(os.path.relpath(f.path, self.root).replace("\\", "/").split("/")[0])
                n += 1
        return n
