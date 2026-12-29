"""One small drawing surface, two outputs: SVG and PDF. No library needed.

Units are millimetres from the top left corner. Text is Helvetica (Arial in SVG).
"""
import zlib
from xml.sax.saxutils import escape

K = 72 / 25.4
W = {False: [int(x) for x in (
    "278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556 556 "
    "556 278 278 584 584 584 556 1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778 667 778 "
    "722 667 611 722 667 944 667 667 611 278 278 278 469 556 333 556 556 500 556 556 278 556 556 222 222 "
    "500 222 833 556 556 556 556 333 500 278 556 500 722 500 500 500 334 260 334 584 ").split()],
     True: [int(x) for x in (
    "278 333 474 556 556 889 722 238 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556 556 "
    "556 333 333 584 584 584 611 975 722 722 722 722 667 611 778 722 278 556 722 611 833 722 778 667 778 "
    "722 667 611 722 667 944 667 667 611 333 278 333 584 556 333 556 611 556 611 556 333 611 611 278 278 "
    "556 278 889 611 611 611 611 389 556 333 611 556 778 556 556 500 389 280 389 584 ").split()]}


def width(s, size, bold=False):
    """Width of a text in mm for a font size in mm."""
    t = W[bold]
    return sum(t[ord(c) - 32] if 32 <= ord(c) < 127 else 600 for c in s) * size / 1000


def fit(s, room, size, bold=False, smallest=1.6):
    """Text and size that stay inside room: smaller first, then cut."""
    s = str(s)
    w = width(s, size, bold)
    if w <= room or not s:
        return s, size
    if size * room / w >= smallest:
        return s, size * room / w
    while s and width(s + "...", smallest, bold) > room:
        s = s[:-1]
    return s + "...", smallest


class Page:
    def __init__(self, w=420, h=297):
        self.w, self.h, self.ops = w, h, []

    def line(self, *pts, lw=0.25, dash=None, color="#000000", close=False, fill=None):
        """line(x1, y1, x2, y2, ...)"""
        self.ops.append(("p", list(zip(pts[::2], pts[1::2])), lw, dash, color, close, fill))

    def rect(self, x, y, w, h, fill=None, lw=0.25, color="#000000"):
        self.line(x, y, x + w, y, x + w, y + h, x, y + h, close=True, fill=fill, lw=lw, color=color)

    def circle(self, x, y, r, fill=None, lw=0.25, color="#000000"):
        self.ops.append(("c", x, y, r, lw, color, fill))

    def text(self, x, y, s, size=2.5, bold=False, anchor="start", color="#000000", room=None):
        """y is the middle of the text."""
        s = str(s)
        if room:
            s, size = fit(s, room, size, bold)
        self.ops.append(("t", x, y, s, size, bold, anchor, color))

    def svg(self):
        o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}mm" height="{self.h}mm" '
             f'viewBox="0 0 {self.w} {self.h}" font-family="Helvetica, Arial, sans-serif">',
             f'<rect width="{self.w}" height="{self.h}" fill="#ffffff"/>']
        n = lambda v: f"{v:.2f}".rstrip("0").rstrip(".")
        for p in self.ops:
            if p[0] == "p":
                _, pts, lw, dash, col, close, fill = p
                d = f' stroke-dasharray="{" ".join(map(str, dash))}"' if dash else ""
                o.append(f'<{"polygon" if close else "polyline"} points="'
                         + " ".join(f"{n(x)},{n(y)}" for x, y in pts)
                         + f'" fill="{fill or "none"}" stroke="{col}" stroke-width="{lw}"{d}/>')
            elif p[0] == "c":
                _, x, y, r, lw, col, fill = p
                o.append(f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="{fill or "none"}" '
                         f'stroke="{col}" stroke-width="{lw}"/>')
            else:
                _, x, y, s, size, bold, anchor, col = p
                b = ' font-weight="bold"' if bold else ""
                o.append(f'<text x="{n(x)}" y="{n(y + 0.35 * size)}" font-size="{n(size)}" text-anchor="{anchor}" '
                         f'fill="{col}"{b}>{escape(s)}</text>')
        return "\n".join(o + ["</svg>"]) + "\n"

    def pdf_stream(self):
        o = []
        rgb = lambda c: " ".join(f"{int(c[i:i + 2], 16) / 255:.3f}" for i in (1, 3, 5))
        P = lambda x, y: f"{x * K:.2f} {(self.h - y) * K:.2f}"
        for p in self.ops:
            if p[0] == "p":
                _, pts, lw, dash, col, close, fill = p
                o.append(f"{rgb(col)} RG {lw * K:.2f} w [{' '.join(f'{d * K:.2f}' for d in dash or ())}] 0 d")
                if fill:
                    o.append(f"{rgb(fill)} rg")
                o.append(f"{P(*pts[0])} m " + " ".join(f"{P(*q)} l" for q in pts[1:])
                         + (" h" if close else "") + (" B" if fill else " S"))
            elif p[0] == "c":
                _, x, y, r, lw, col, fill = p
                k = 0.5523 * r
                o.append(f"{rgb(col)} RG {lw * K:.2f} w [] 0 d" + (f" {rgb(fill)} rg" if fill else ""))
                o.append(f"{P(x + r, y)} m {P(x + r, y + k)} {P(x + k, y + r)} {P(x, y + r)} c "
                         f"{P(x - k, y + r)} {P(x - r, y + k)} {P(x - r, y)} c "
                         f"{P(x - r, y - k)} {P(x - k, y - r)} {P(x, y - r)} c "
                         f"{P(x + k, y - r)} {P(x + r, y - k)} {P(x + r, y)} c " + ("B" if fill else "S"))
            else:
                _, x, y, s, size, bold, anchor, col = p
                w = width(s, size, bold)
                x -= {"start": 0, "middle": w / 2, "end": w}[anchor]
                t = s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                o.append(f"BT {rgb(col)} rg /F{2 if bold else 1} {size * K:.2f} Tf {P(x, y + 0.35 * size)} Td ({t}) Tj ET")
        return "\n".join(o).encode("cp1252", "replace")


def write_pdf(path, pages, title=""):
    """pages: list of (Page, bookmark)"""
    obj = [b"", b""]                                     # 1 catalog, 2 page tree
    add = lambda b: obj.append(b) or len(obj)
    esc = lambda s: s.replace("\\", "").replace("(", "\\(").replace(")", "\\)").encode("cp1252", "replace")
    f1 = add(b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>")
    f2 = add(b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica-Bold/Encoding/WinAnsiEncoding>>")
    kids = []
    for pg, _ in pages:
        z = zlib.compress(pg.pdf_stream())
        c = add(b"<</Filter/FlateDecode/Length %d>>stream\n" % len(z) + z + b"\nendstream")
        kids.append(add(f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 {pg.w * K:.2f} {pg.h * K:.2f}]/Contents {c} 0 R"
                        f"/Resources<</Font<</F1 {f1} 0 R/F2 {f2} 0 R>>>>>>".encode()))
    root = len(obj) + 1
    n = len(pages)
    add(f"<</Type/Outlines/First {root + 1} 0 R/Last {root + n} 0 R/Count {n}>>".encode())
    for i, (_, name) in enumerate(pages):
        nav = (f"/Prev {root + i} 0 R" if i else "") + (f"/Next {root + i + 2} 0 R" if i < n - 1 else "")
        add(b"<</Title(" + esc(name) + f")/Parent {root} 0 R/Dest[{kids[i]} 0 R/Fit]{nav}>>".encode())
    info = add(b"<</Title(" + esc(title) + b")/Producer(pid-to-io-list)>>")
    obj[0] = f"<</Type/Catalog/Pages 2 0 R/Outlines {root} 0 R/PageMode/UseOutlines>>".encode()
    obj[1] = f"<</Type/Pages/Count {n}/Kids[{' '.join(f'{k} 0 R' for k in kids)}]>>".encode()
    out, pos = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n", []
    for i, b in enumerate(obj, 1):
        pos.append(len(out))
        out += b"%d 0 obj\n" % i + b + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(obj) + 1) + b"".join(b"%010d 00000 n \n" % p for p in pos)
    out += f"trailer<</Size {len(obj) + 1}/Root 1 0 R/Info {info} 0 R>>\nstartxref\n{x}\n%%EOF\n".encode()
    with open(path, "wb") as fh:
        fh.write(out)
