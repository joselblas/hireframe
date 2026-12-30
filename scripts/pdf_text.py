#!/usr/bin/env python3
"""Read the text of a PDF on this computer. Standard library only, Python 3.8+.

Uses `pdftotext` when it is installed. Otherwise a small reader handles what CVs are really
made of: text exported from Word, Pages, Google Docs, Chrome, InDesign or Figma. It follows
the page tree, decodes FlateDecode streams and object streams, maps glyphs to letters through
ToUnicode (or the font's encoding) and rebuilds lines from the text positions.

It does not do OCR. A scanned CV has no text inside, and encrypted files cannot be read: both
raise PdfTextError with a sentence the person can act on, instead of returning rubbish.
"""
import re
import shutil
import subprocess
import tempfile
import zlib
from pathlib import Path

MAX_PAGES = 30
MAX_STREAM = 24 * 1024 * 1024
MAX_OBJECTS = 60000


class PdfTextError(ValueError):
    """Message is written for the person who chose the file."""


# ---------------------------------------------------------------- object syntax
class Name(str):
    __slots__ = ()


class Ref(tuple):
    __slots__ = ()


class Op(str):
    __slots__ = ()


_WS = b"\x00\t\n\x0c\r "
_DELIM = b"()<>[]{}/%"
_ESC = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\x0c", b"(": b"(", b")": b")", b"\\": b"\\"}


class Lexer:
    def __init__(self, buf, pos=0):
        self.b, self.p, self.n = buf, pos, len(buf)

    def skip(self):
        b, n = self.b, self.n
        while self.p < n:
            c = b[self.p]
            if c in _WS:
                self.p += 1
            elif c == 0x25:  # comment
                while self.p < n and b[self.p] not in b"\r\n":
                    self.p += 1
            else:
                return

    def _string(self):
        b, depth, out = self.b, 1, bytearray()
        self.p += 1
        while self.p < self.n:
            c = b[self.p:self.p + 1]
            self.p += 1
            if c == b"\\":
                e = b[self.p:self.p + 1]
                self.p += 1
                if e in _ESC:
                    out += _ESC[e]
                elif e.isdigit() and e < b"8":
                    o = e
                    while len(o) < 3 and b[self.p:self.p + 1].isdigit() and b[self.p:self.p + 1] < b"8":
                        o += b[self.p:self.p + 1]
                        self.p += 1
                    out.append(int(o, 8) & 255)
                elif e == b"\r":
                    if b[self.p:self.p + 1] == b"\n":
                        self.p += 1
                elif e != b"\n":
                    out += e
            elif c == b"(":
                depth += 1
                out += c
            elif c == b")":
                depth -= 1
                if not depth:
                    break
                out += c
            else:
                out += c
        return bytes(out)

    def value(self, depth=0):
        """Next object, an Op for a bare keyword, or None at the end."""
        self.skip()
        if self.p >= self.n or depth > 60:
            return None
        b, c = self.b, self.b[self.p:self.p + 1]
        if c == b"(":
            return self._string()
        if c == b"<":
            if b[self.p:self.p + 2] == b"<<":
                self.p += 2
                d = {}
                while True:
                    self.skip()
                    if self.p >= self.n:
                        return d
                    if b[self.p:self.p + 2] == b">>":
                        self.p += 2
                        return d
                    k = self.value(depth + 1)
                    if k is None:
                        return d
                    self.skip()
                    if b[self.p:self.p + 2] == b">>":
                        continue
                    d[str(k) if isinstance(k, str) else repr(k)] = self.ref_or_value(depth + 1)
            end = b.find(b">", self.p)
            end = self.n if end < 0 else end
            h = re.sub(rb"[^0-9A-Fa-f]", b"", b[self.p + 1:end])
            self.p = end + 1
            return bytes.fromhex((h + b"0" * (len(h) % 2)).decode("ascii"))
        if c == b"[":
            self.p += 1
            a = []
            while True:
                self.skip()
                if self.p >= self.n:
                    return a
                if b[self.p:self.p + 1] == b"]":
                    self.p += 1
                    return a
                before = self.p
                a.append(self.ref_or_value(depth + 1))
                if self.p == before:
                    self.p += 1
        if c == b"/":
            self.p += 1
            s = self.p
            while self.p < self.n and b[self.p] not in _WS and b[self.p] not in _DELIM:
                self.p += 1
            raw = re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), b[s:self.p])
            return Name(raw.decode("latin-1"))
        s = self.p
        while self.p < self.n and b[self.p] not in _WS and b[self.p] not in _DELIM:
            self.p += 1
        if self.p == s:  # stray delimiter
            self.p += 1
            return Op("")
        w = b[s:self.p]
        try:
            return int(w)
        except ValueError:
            pass
        try:
            return float(w)
        except ValueError:
            pass
        t = w.decode("latin-1")
        return {"true": True, "false": False}.get(t, Op(t))

    def ref_or_value(self, depth=0):
        v = self.value(depth)
        if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
            m = re.compile(rb"[\x00\t\n\x0c\r ]+(\d+)[\x00\t\n\x0c\r ]+R(?![A-Za-z0-9])").match(self.b, self.p)
            if m:
                self.p = m.end()
                return Ref((v, int(m.group(1))))
        return None if v == "null" and isinstance(v, Op) else v


# ---------------------------------------------------------------- document
def _inflate(data):
    d = zlib.decompressobj()
    try:
        out = d.decompress(data, MAX_STREAM)
    except zlib.error:
        out = b""
        d = zlib.decompressobj(-15)
        for skip in (2, 0):
            try:
                out = zlib.decompressobj(-15).decompress(data[skip:], MAX_STREAM)
                break
            except zlib.error:
                continue
    return out


def _unpredict(data, parms):
    pred = parms.get("Predictor", 1) if isinstance(parms, dict) else 1
    if not isinstance(pred, int) or pred < 10:
        return data
    cols = parms.get("Columns", 1) * parms.get("Colors", 1) * parms.get("BitsPerComponent", 8) // 8
    out, prev, i = bytearray(), bytearray(cols), 0
    while i < len(data):
        ft, row = data[i], bytearray(data[i + 1:i + 1 + cols])
        i += cols + 1
        for x in range(len(row)):
            a, up = row[x - 1] if x else 0, prev[x]
            if ft == 1:
                row[x] = (row[x] + a) & 255
            elif ft == 2:
                row[x] = (row[x] + up) & 255
            elif ft == 3:
                row[x] = (row[x] + (a + up) // 2) & 255
            elif ft == 4:
                c = prev[x - 1] if x else 0
                p = a + up - c
                pa, pb, pc = abs(p - a), abs(p - up), abs(p - c)
                row[x] = (row[x] + (a if pa <= pb and pa <= pc else up if pb <= pc else c)) & 255
        out += row
        prev = row + bytearray(cols - len(row))
    return bytes(out)


class Doc:
    def __init__(self, data):
        self.data, self.objs, self.streams = data, {}, {}
        for i, m in enumerate(re.finditer(rb"(?<!\d)(\d{1,10})[\x00\t\n\x0c\r ]+(\d{1,5})[\x00\t\n\x0c\r ]+obj\b", data)):
            if i > MAX_OBJECTS:
                break
            lx = Lexer(data, m.end())
            val, num = lx.ref_or_value(), int(m.group(1))
            self.objs[num] = val  # later definitions win: that is how incremental saves work
            self.streams.pop(num, None)
            if isinstance(val, dict):
                lx.skip()
                if data[lx.p:lx.p + 6] == b"stream":
                    s = lx.p + 6
                    s += 2 if data[s:s + 2] == b"\r\n" else 1 if data[s:s + 1] in (b"\n", b"\r") else 0
                    self.streams[num] = s
        for num in list(self.streams):
            d = self.objs[num]
            if d.get("Type") == "ObjStm":
                self._object_stream(num)

    def get(self, v):
        for _ in range(20):
            if not isinstance(v, Ref):
                return v
            v = self.objs.get(v[0])
        return None

    def stream(self, num):
        d, s = self.objs.get(num), self.streams.get(num)
        if s is None or not isinstance(d, dict):
            return b""
        ln = self.get(d.get("Length"))
        if not (isinstance(ln, int) and self.data[s + ln:s + ln + 20].lstrip(_WS).startswith(b"endstream")):
            e = self.data.find(b"endstream", s)
            ln = (e if e >= 0 else len(self.data)) - s
        raw = self.data[s:s + ln]
        filters, parms = self.get(d.get("Filter")), self.get(d.get("DecodeParms"))
        filters = filters if isinstance(filters, list) else [filters] if filters else []
        parms = parms if isinstance(parms, list) else [parms] * max(1, len(filters))
        for i, f in enumerate(filters):
            f = self.get(f)
            if f in ("FlateDecode", "Fl"):
                raw = _unpredict(_inflate(raw), self.get(parms[i]) if i < len(parms) else None)
            elif f in ("ASCIIHexDecode", "AHx"):
                h = re.sub(rb"[^0-9A-Fa-f]", b"", raw.split(b">")[0])
                raw = bytes.fromhex((h + b"0" * (len(h) % 2)).decode("ascii"))
            elif f in ("ASCII85Decode", "A85"):
                import base64
                body = re.sub(rb"\s+", b"", raw).split(b"~>")[0]
                try:
                    raw = base64.a85decode(body[2:] if body.startswith(b"<~") else body)
                except ValueError:
                    return b""
            else:
                return b""  # images and rare filters carry no text
        return raw

    def _object_stream(self, num):
        d, body = self.objs[num], self.stream(num)
        n, first = self.get(d.get("N")), self.get(d.get("First"))
        if not isinstance(n, int) or not isinstance(first, int):
            return
        head = Lexer(body[:first])
        for _ in range(min(n, MAX_OBJECTS)):
            onum, off = head.value(), head.value()
            if not isinstance(onum, int) or not isinstance(off, int):
                return
            if onum not in self.streams:
                self.objs[onum] = Lexer(body, first + off).ref_or_value()

    def pages(self):
        root = next((o for o in self.objs.values() if isinstance(o, dict) and o.get("Type") == "Catalog"), None)
        out, seen = [], set()

        def walk(ref, res):
            node = self.get(ref)
            key = ref[0] if isinstance(ref, Ref) else id(node)
            if not isinstance(node, dict) or key in seen or len(out) >= MAX_PAGES:
                return
            seen.add(key)
            res = self.get(node.get("Resources")) or res
            if isinstance(self.get(node.get("Kids")), list):
                for k in self.get(node["Kids"]):
                    walk(k, res)
            else:
                out.append((node, res))
        if root:
            walk(root.get("Pages"), {})
        if not out:
            out = [(o, self.get(o.get("Resources")) or {}) for o in self.objs.values() if isinstance(o, dict) and o.get("Type") == "Page"][:MAX_PAGES]
        return out


# ---------------------------------------------------------------- fonts
_GLYPHS = {
    "space": " ", "period": ".", "comma": ",", "colon": ":", "semicolon": ";", "hyphen": "-", "minus": "-", "endash": "\u2013", "emdash": "\u2014",
    "parenleft": "(", "parenright": ")", "slash": "/", "backslash": "\\", "at": "@", "ampersand": "&", "plus": "+", "equal": "=", "percent": "%",
    "numbersign": "#", "underscore": "_", "bar": "|", "bullet": "\u2022", "periodcentered": "\u00b7", "quotesingle": "'", "quotedbl": '"',
    "quoteleft": "\u2018", "quoteright": "\u2019", "quotedblleft": "\u201c", "quotedblright": "\u201d", "exclam": "!", "question": "?", "asterisk": "*",
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "fi": "fi", "fl": "fl", "ff": "ff", "ffi": "ffi", "ffl": "ffl", "Euro": "\u20ac", "dollar": "$", "sterling": "\u00a3", "germandbls": "\u00df",
    "exclamdown": "\u00a1", "questiondown": "\u00bf", "ordfeminine": "\u00aa", "ordmasculine": "\u00ba", "degree": "\u00b0", "ellipsis": "\u2026",
    "bracketleft": "[", "bracketright": "]", "greater": ">", "less": "<", "dotlessi": "\u0131", "ae": "\u00e6", "AE": "\u00c6", "oslash": "\u00f8", "Oslash": "\u00d8",
}
_MARKS = {"acute": "\u0301", "grave": "\u0300", "dieresis": "\u0308", "circumflex": "\u0302", "tilde": "\u0303", "cedilla": "\u0327", "ring": "\u030a", "caron": "\u030c"}


def _glyph(name):
    import unicodedata
    if name in _GLYPHS:
        return _GLYPHS[name]
    if len(name) == 1:
        return name
    m = re.match(r"^uni([0-9A-Fa-f]{4})", name) or re.match(r"^u([0-9A-Fa-f]{4,6})$", name)
    if m:
        return chr(int(m.group(1), 16))
    m = re.match(r"^([A-Za-z])(%s)$" % "|".join(_MARKS), name)
    if m:
        return unicodedata.normalize("NFC", m.group(1) + _MARKS[m.group(2)])
    return _glyph(name.split(".")[0]) if "." in name[1:] else ""


def _cmap(body):
    """Return (code byte widths, {code: text}) from a ToUnicode CMap."""
    def u(h):
        b = bytes.fromhex(h if len(h) % 2 == 0 else "0" + h)
        return b.decode("utf-16-be", "ignore") if len(b) > 1 else b.decode("latin-1")
    txt, out, widths = body.decode("latin-1"), {}, set()
    for blk in re.findall(r"begincodespacerange(.*?)endcodespacerange", txt, re.S):
        widths.update(len(a) // 2 for a in re.findall(r"<\s*([0-9A-Fa-f]+)\s*>", blk))
    for blk in re.findall(r"beginbfchar(.*?)endbfchar", txt, re.S):
        for a, b in re.findall(r"<\s*([0-9A-Fa-f]+)\s*>\s*<\s*([0-9A-Fa-f ]*)\s*>", blk):
            out[int(a, 16)] = u(b.replace(" ", ""))
    for blk in re.findall(r"beginbfrange(.*?)endbfrange", txt, re.S):
        for a, b, arr, one in re.findall(r"<\s*([0-9A-Fa-f]+)\s*>\s*<\s*([0-9A-Fa-f]+)\s*>\s*(?:\[(.*?)\]|<\s*([0-9A-Fa-f ]+)\s*>)", blk, re.S):
            lo, hi = int(a, 16), int(b, 16)
            if hi - lo > 65535:
                continue
            if arr:
                for i, h in enumerate(re.findall(r"<\s*([0-9A-Fa-f]+)\s*>", arr)):
                    out[lo + i] = u(h)
            else:
                base = u(one.replace(" ", ""))
                for i in range(hi - lo + 1):
                    if base:
                        out[lo + i] = base[:-1] + chr(min(0x10FFFF, ord(base[-1]) + i))
    return widths or {1}, out


class Font:
    def __init__(self, doc, d):
        g = doc.get
        self.two = g(d.get("Subtype")) == "Type0"
        self.map, self.w, self.dw, self.widths = {}, {}, 500.0, {1}
        tu = d.get("ToUnicode")
        if isinstance(tu, Ref):
            self.widths, self.map = _cmap(doc.stream(tu[0]))
        self.known = bool(self.map)
        if self.two:
            self.widths = {2} if not self.map or 2 in self.widths else self.widths
            desc = g((g(d.get("DescendantFonts")) or [None])[0]) or {}
            self.dw = float(g(desc.get("DW")) or 1000)
            arr, i = g(desc.get("W")) or [], 0
            while i + 1 < len(arr):
                a, b = g(arr[i]), g(arr[i + 1])
                if isinstance(b, list):
                    for k, x in enumerate(b):
                        self.w[a + k] = g(x)
                    i += 2
                elif i + 2 < len(arr):
                    for k in range(a, min(b, a + 70000) + 1):
                        self.w[k] = g(arr[i + 2])
                    i += 3
                else:
                    break
            return
        self.widths = {1}
        first = g(d.get("FirstChar")) or 0
        for k, x in enumerate(g(d.get("Widths")) or []):
            self.w[first + k] = g(x)
        if g(d.get("Subtype")) == "Type3":  # widths are in glyph space there
            fm = g(d.get("FontMatrix")) or [0.001]
            self.w = {k: (v or 0) * float(fm[0] or 0.001) * 1000 for k, v in self.w.items()}
        enc = g(d.get("Encoding"))
        base = enc if isinstance(enc, Name) else (enc or {}).get("BaseEncoding") if isinstance(enc, dict) else None
        codec = "mac_roman" if base == "MacRomanEncoding" else "cp1252"
        table = {i: bytes([i]).decode(codec, "ignore") for i in range(32, 256)}
        if isinstance(enc, dict):
            code = 0
            for x in g(enc.get("Differences")) or []:
                x = g(x)
                if isinstance(x, Name):
                    if _glyph(str(x)):
                        table[code] = _glyph(str(x))
                    code += 1
                elif isinstance(x, int):
                    code = x
        for k, v in table.items():
            self.map.setdefault(k, v)

    def decode(self, s):
        """Yield (text, width in text units, is a one-byte space)."""
        step = 2 if self.two and 2 in self.widths else 1
        for i in range(0, len(s) - step + 1, step):
            code = int.from_bytes(s[i:i + step], "big")
            w = self.w.get(code, self.dw)
            yield self.map.get(code, "" if self.known or not self.two else "\ufffd"), float(w if isinstance(w, (int, float)) else self.dw) / 1000.0, step == 1 and code == 32


# ---------------------------------------------------------------- page text
def _mul(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


_ID = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


class Page:
    """Runs the text operators and writes lines in the order the document draws them."""

    def __init__(self, doc):
        self.doc, self.fonts, self.out = doc, {}, []
        self.x = self.y = None
        self.size = 10.0

    def font(self, res, name):
        ref = (self.doc.get(res.get("Font")) or {}).get(str(name))
        key = ref[0] if isinstance(ref, Ref) else (id(res), str(name))
        if key not in self.fonts:
            d = self.doc.get(ref)
            self.fonts[key] = Font(self.doc, d) if isinstance(d, dict) else None
        return self.fonts[key]

    def put(self, text, x, y, end, size):
        if not text:
            return
        size = max(abs(size), 1.0)
        if self.y is not None:
            dy = abs(y - self.y)
            if dy > 0.45 * max(size, self.size):
                self.out.append("\n\n" if dy > 2.1 * max(size, self.size) else "\n")
            elif x < self.x - 1.5 * size:
                self.out.append("\n")
            elif x - self.x > 1.8 * size:
                self.out.append("  ")
            elif x - self.x > 0.16 * size and self.out and not self.out[-1].endswith(" ") and not text.startswith(" "):
                self.out.append(" ")
        self.out.append(text)
        self.x, self.y, self.size = end, y, size

    def run(self, body, res, ctm, depth=0):
        lx, st = Lexer(body), []
        tm = tlm = _ID
        font, fs, tc, tw, th, tl, rise = None, 10.0, 0.0, 0.0, 1.0, 0.0, 0.0
        stack = []

        def num(i, d=0.0):
            return float(st[i]) if len(st) >= -i and isinstance(st[i], (int, float)) else d

        def show(s):
            nonlocal tm
            if font is None or not isinstance(s, bytes):
                return
            m = _mul((fs * th, 0, 0, fs, 0, rise), _mul(tm, ctm))
            size = (m[2] ** 2 + m[3] ** 2) ** 0.5
            txt, adv = [], 0.0
            for ch, w, sp in font.decode(s):
                txt.append(ch)
                adv += (w * fs + tc + (tw if sp else 0.0)) * th
            tm = _mul((1, 0, 0, 1, adv, 0), tm)
            e = _mul((fs * th, 0, 0, fs, 0, rise), _mul(tm, ctm))
            self.put("".join(txt), m[4], m[5], e[4], size)

        while True:
            v = lx.value()
            if v is None:
                return
            if not isinstance(v, Op):
                st.append(v)
                if len(st) > 400:
                    st = st[-50:]
                continue
            o = str(v)
            if o == "BT":
                tm = tlm = _ID
            elif o == "Tf" and len(st) > 1:
                font, fs = self.font(res, st[-2]), num(-1, 10.0)
            elif o in ("Td", "TD"):
                if o == "TD":
                    tl = -num(-1)
                tm = tlm = _mul((1, 0, 0, 1, num(-2), num(-1)), tlm)
            elif o == "Tm" and len(st) > 5:
                tm = tlm = tuple(num(i) for i in range(-6, 0))
            elif o == "T*":
                tm = tlm = _mul((1, 0, 0, 1, 0, -tl), tlm)
            elif o == "TL":
                tl = num(-1)
            elif o == "Tc":
                tc = num(-1)
            elif o == "Tw":
                tw = num(-1)
            elif o == "Tz":
                th = num(-1, 100.0) / 100.0
            elif o == "Ts":
                rise = num(-1)
            elif o == "Tj" and st:
                show(st[-1])
            elif o in ("'", '"') and st:
                if o == '"':
                    tw, tc = num(-3), num(-2)
                tm = tlm = _mul((1, 0, 0, 1, 0, -tl), tlm)
                show(st[-1])
            elif o == "TJ" and st and isinstance(st[-1], list):
                for x in st[-1]:
                    if isinstance(x, bytes):
                        show(x)
                    elif isinstance(x, (int, float)):
                        tm = _mul((1, 0, 0, 1, -x / 1000.0 * fs * th, 0), tm)
            elif o == "cm" and len(st) > 5:
                ctm = _mul(tuple(num(i) for i in range(-6, 0)), ctm)
            elif o == "q":
                stack.append((ctm, font, fs, tc, tw, th, tl, rise))
            elif o == "Q" and stack:
                ctm, font, fs, tc, tw, th, tl, rise = stack.pop()
            elif o == "BI":  # inline image: jump over its bytes
                e = re.compile(rb"[\s]EI(?=[\s]|$)").search(body, lx.p)
                lx.p = e.end() if e else lx.n
            elif o == "Do" and st and depth < 6:
                ref = (self.doc.get(res.get("XObject")) or {}).get(str(st[-1]))
                d = self.doc.get(ref)
                if isinstance(ref, Ref) and isinstance(d, dict) and d.get("Subtype") == "Form":
                    mx = self.doc.get(d.get("Matrix"))
                    mx = tuple(float(q) for q in mx) if isinstance(mx, list) and len(mx) == 6 else _ID
                    self.run(self.doc.stream(ref[0]), self.doc.get(d.get("Resources")) or res, _mul(mx, ctm), depth + 1)
            st = []


def _tidy(t):
    t = t.replace("\r", "\n").replace("\u00a0", " ").replace("\u00ad", "").replace("\ufb01", "fi").replace("\ufb02", "fl")
    t = "".join(c for c in t if c in "\n\t" or ord(c) >= 32)
    t = re.sub(r"[ \t]+\n", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def _readable(t):
    letters = sum(c.isalpha() for c in t)
    odd = t.count("\ufffd") + sum(0xE000 <= ord(c) <= 0xF8FF for c in t)
    return letters >= 40 and odd < letters * 0.1


def builtin_text(data):
    doc = Doc(data)
    if re.search(rb"/Encrypt\b\s*(\d+\s+\d+\s+R|<<)", data):
        raise PdfTextError("This PDF is protected, so its text cannot be read. Export it again without a password, or use the Word file.")
    out = []
    for node, res in doc.pages():
        c = node.get("Contents")
        got = doc.get(c)
        refs = got if isinstance(got, list) else [c]
        body = b"\n".join(doc.stream(r[0]) for r in refs if isinstance(r, Ref))
        pg = Page(doc)
        try:
            pg.run(body, res or {}, _ID)
        except (ValueError, TypeError, IndexError, KeyError, AttributeError, OverflowError):
            pass  # keep what this page gave; the readability check below decides if it is enough
        out.append("".join(pg.out))
    return _tidy("\n\n".join(out))


def _poppler(data):
    exe = shutil.which("pdftotext")
    if not exe:
        return ""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "in.pdf"
        p.write_bytes(data)
        try:
            r = subprocess.run([exe, "-enc", "UTF-8", str(p), "-"], capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return ""
    return _tidy(r.stdout.decode("utf-8", "ignore")) if r.returncode == 0 else ""


def extract(data):
    """Return (text, method). Raises PdfTextError when there is no readable text."""
    if b"%PDF-" not in data[:1024]:
        raise PdfTextError("That file is not a PDF.")
    t = _poppler(data)
    if _readable(t):
        return t, "pdftotext"
    try:
        t = builtin_text(data)
    except PdfTextError:
        raise
    except (ValueError, TypeError, IndexError, KeyError, RecursionError, MemoryError, OverflowError):
        t = ""
    if not _readable(t):
        raise PdfTextError("I could not find readable text in this PDF. It may be a scan or an image. Use the Word file, or paste the text.")
    return t, "built-in reader"


if __name__ == "__main__":
    import sys
    txt, how = extract(Path(sys.argv[1]).read_bytes())
    print(txt)
    print("\n[%s]" % how, file=sys.stderr)
