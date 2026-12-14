"""The proposal document as a PDF on TalkSasa letterhead (proposals.py attaches it to the email).

The proposal is written and edited as plain text, and this lays it out:

    # Title                      the proposal's title
    Prepared for: Umoja SACCO    lines before the first heading: "Label:" in bold
    ## Heading                   a section heading
    - item                       a bullet
    1. step                      a numbered line
    **words**                    bold words anywhere
    (a blank line)               a little space

Every page has the letterhead (the logo, the title of the document and our web address) and a
footer with the company's address, email and phone numbers from company_facts.yaml. Only the PDF
core fonts are used (Helvetica), with their widths from pdfminer (installed with pdfplumber), so
nothing new needs installing. Characters Helvetica can't show come out as "?".
"""
import re
import zlib
from pathlib import Path

from pdfminer.fontmetrics import FONT_METRICS

LOGO = Path(__file__).parent / "static" / "proposal_logo.jpg"
W, H = 595.28, 841.89               # A4, in points
LEFT, RIGHT = 56, W - 56
TOP, BOTTOM = 128, H - 92            # where the text may go, measured from the top
FONTS = {"R": "Helvetica", "B": "Helvetica-Bold", "I": "Helvetica-Oblique"}
WIDTHS = {k: FONT_METRICS[name][1] for k, name in FONTS.items()}

INK = (0.122, 0.161, 0.216)          # the company profile's colours
GREY = (0.42, 0.447, 0.502)
PURPLE = (0.451, 0.278, 0.949)
CYAN = (0.086, 0.784, 0.910)
CORAL = (1.0, 0.459, 0.373)
NIGHT = (0.043, 0.063, 0.125)
WHITE = (1, 1, 1)
LIGHT = (0.75, 0.77, 0.81)


def width(text, font, size):
    text = text.translate(LOOKALIKES)
    w = WIDTHS[font]
    return sum(w.get(ch, 556) for ch in text) * size / 1000


LOOKALIKES = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2212": "-", "\u00a0": " ",
                            "\u202f": " ", "\u2009": " ", "\u200b": "", "\u2032": "'", "\u2192": "->"})


def _pdf_text(text):
    data = text.translate(LOOKALIKES).encode("cp1252", errors="replace")
    return b"(" + data.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def _runs(text, font="R"):
    """[(text, font)]: **bold** parts in bold."""
    out = []
    for i, part in enumerate(re.split(r"\*\*", text)):
        if part:
            out.append((part, "B" if i % 2 else font))
    return out


def _words(runs):
    """[(word, font, space_before)] from runs, keeping where the spaces were."""
    out, space = [], False
    for text, font in runs:
        for tok in re.split(r"(\s+)", text):
            if not tok:
                continue
            if tok.isspace():
                space = True
                continue
            out.append((tok, font, space and bool(out)))
            space = False
    return out


def wrap(runs, size, room):
    """The runs broken into lines no wider than room: [[(text, font)]]."""
    lines, line, used = [], [], 0.0
    for word, font, space in _words(runs):
        gap = width(" ", font, size) if (space and line) else 0
        w = width(word, font, size)
        if line and used + gap + w > room:
            lines.append(line)
            line, used, gap = [], 0.0, 0
        line.append(((" " + word) if gap else word, font))
        used += gap + w
    if line:
        lines.append(line)
    return lines or [[("", "R")]]


def _jpeg_size(data):
    """(width, height, colour components) from a JPEG's frame header."""
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        length = int.from_bytes(data[i + 2:i + 4], "big")
        if marker in (0xC0, 0xC1, 0xC2):
            h = int.from_bytes(data[i + 5:i + 7], "big")
            w = int.from_bytes(data[i + 7:i + 9], "big")
            return w, h, data[i + 9]
        i += 2 + length
    raise ValueError("not a JPEG")


class Pdf:
    def __init__(self, footer_left, footer_right, heading, site, logo=None):
        self.pages, self.ops = [], None
        self.footer_left, self.footer_right, self.heading, self.site = footer_left, footer_right, heading, site
        self.logo = logo
        self.y = TOP
        self.new_page()

    # -- drawing, with y measured from the top of the page
    def text(self, x, y, text, font="R", size=10.5, color=INK):
        self.ops.append(b"BT /F%s %.2f Tf %.3f %.3f %.3f rg %.2f %.2f Td " % (
            font.encode(), size, *color, x, H - y) + _pdf_text(text) + b" Tj ET")

    def rect(self, x, y, w, h, color):
        self.ops.append(b"%.3f %.3f %.3f rg %.2f %.2f %.2f %.2f re f" % (*color, x, H - y - h, w, h))

    def bar(self, y, h=4):
        """The profile's three-colour band across the page."""
        self.rect(0, y, W * .36, h, CYAN)
        self.rect(W * .36, y, W * .08, h, CORAL)
        self.rect(W * .44, y, W * .56, h, PURPLE)

    def right(self, y, text, font, size, color):
        self.text(RIGHT - width(text, font, size), y, text, font, size, color)

    def new_page(self):
        self.ops = []
        self.pages.append(self.ops)
        if self.logo:
            self.ops.append(b"q 54 0 0 48 %.2f %.2f cm /Logo Do Q" % (LEFT - 4, H - 30 - 48))
        else:
            self.text(LEFT, 62, "TalkSasa", "B", 20, PURPLE)
        self.right(46, "PROPOSAL", "B", 9, PURPLE)
        self.right(66, self.heading, "B", 14, INK)
        self.right(82, self.site, "R", 9, GREY)
        self.bar(98)
        self.y = TOP

    def room(self, need):
        if self.y + need > BOTTOM:
            self.new_page()

    def paragraph(self, runs, size=10.5, indent=0, lead=None, gap=4, color=INK, marker=None):
        lead = lead or size * 1.45
        lines = wrap(runs, size, RIGHT - LEFT - indent)
        for n, line in enumerate(lines):
            self.room(lead)
            if n == 0 and marker:
                text, font, mcolor = marker
                self.text(LEFT + indent - 14, self.y + size, text, font, size, mcolor)
            x = LEFT + indent
            for text, font in line:
                self.text(x, self.y + size, text, font, size, color)
                x += width(text, font, size)
            self.y += lead
        self.y += gap

    def footers(self):
        total = len(self.pages)
        for n, ops in enumerate(self.pages, 1):
            self.ops = ops
            top = H - 64
            self.bar(top - 4, 4)
            self.rect(0, top, W, 64, NIGHT)
            for i, line in enumerate(self.footer_left[:3]):
                self.text(LEFT, top + 18 + i * 13, line, "B" if i == 0 else "R", 10 if i == 0 else 8.5,
                          WHITE if i == 0 else LIGHT)
            for i, line in enumerate(self.footer_right[:2]):
                self.right(top + 18 + i * 13, line, "R", 8.5, LIGHT)
            self.right(top + 18 + 2 * 13, f"Page {n} of {total}", "R", 8.5, CYAN)

    def bytes(self):
        self.footers()
        objects = []

        def add(body):
            objects.append(body)
            return len(objects)

        catalog = add(None)
        pages = add(None)
        fonts = {k: add(b"<< /Type /Font /Subtype /Type1 /BaseFont /%s /Encoding /WinAnsiEncoding >>" % name.encode())
                 for k, name in FONTS.items()}
        xobjects = b""
        if self.logo:
            w, h, comps = _jpeg_size(self.logo)
            space = b"/DeviceGray" if comps == 1 else b"/DeviceRGB"
            img = add(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace %s /BitsPerComponent 8 "
                      b"/Filter /DCTDecode /Length %d >>\nstream\n" % (w, h, space, len(self.logo))
                      + self.logo + b"\nendstream")
            xobjects = b" /XObject << /Logo %d 0 R >>" % img
        font_refs = b" ".join(b"/F%s %d 0 R" % (k.encode(), n) for k, n in fonts.items())
        kids = []
        for ops in self.pages:
            data = zlib.compress(b"\n".join(ops))
            content = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(data) + data + b"\nendstream")
            kids.append(add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.2f %.2f] /Contents %d 0 R "
                            b"/Resources << /Font << %s >>%s >> >>" % (pages, W, H, content, font_refs, xobjects)))
        objects[catalog - 1] = b"<< /Type /Catalog /Pages %d 0 R >>" % pages
        objects[pages - 1] = (b"<< /Type /Pages /Count %d /Kids [" % len(kids)
                              + b" ".join(b"%d 0 R" % k for k in kids) + b"] >>")
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for n, body in enumerate(objects, 1):
            offsets.append(len(out))
            out += b"%d 0 obj\n" % n + body + b"\nendobj\n"
        xref = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
        out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
        out += b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, catalog, xref)
        return bytes(out)


def render(document, facts):
    """The proposal text as a PDF on letterhead: bytes. `facts` is company_facts.yaml as data."""
    phones = facts.get("phone") or []
    phones = [phones] if isinstance(phones, str) else phones
    site = str(facts.get("website") or "")
    address = str(facts.get("address") or "")
    city = "Nairobi, Kenya" if "Nairobi" in address else ""
    pdf = Pdf(footer_left=[str(facts.get("company") or "TalkSasa Communications Ltd"), address, city],
              footer_right=[" · ".join(x for x in (str(facts.get("email") or ""), site) if x),
                            "  |  ".join(str(p) for p in phones)],
              heading=str(facts.get("company") or "TalkSasa Communications Ltd"),
              site=" · ".join(x for x in (city, site) if x),
              logo=LOGO.read_bytes() if LOGO.exists() else None)
    before_first_heading = True
    for raw in (document or "").replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if not line.strip():
            pdf.y += 5
            continue
        if line.startswith("# "):
            pdf.room(60)
            pdf.paragraph(_runs(line[2:].strip(), "B"), size=19, lead=24, gap=8)
        elif line.startswith("## "):
            before_first_heading = False
            pdf.room(64)              # a heading never sits alone at the foot of a page
            pdf.y += 8
            pdf.paragraph(_runs(line[3:].strip().upper(), "B"), size=11.5, gap=0, color=INK)
            pdf.rect(LEFT, pdf.y, 34, 2.5, PURPLE)
            pdf.rect(LEFT + 34, pdf.y, 12, 2.5, CYAN)
            pdf.y += 10
        elif re.match(r"^\s*[-*•]\s+", line):
            pdf.paragraph(_runs(re.sub(r"^\s*[-*•]\s+", "", line)), indent=16, gap=3, marker=("•", "B", PURPLE))
        elif re.match(r"^\s*\d+[.)]\s+", line):
            num, rest = re.match(r"^\s*(\d+[.)])\s+(.*)$", line).groups()
            pdf.paragraph(_runs(rest), indent=16, gap=3, marker=(num, "B", PURPLE))
        elif before_first_heading and re.match(r"^[A-Z][A-Za-z ]{1,24}:\s", line):
            label, rest = line.split(":", 1)
            pdf.paragraph([(label + ":", "B")] + _runs(rest), size=10, gap=1, color=INK)
        else:
            pdf.paragraph(_runs(line.strip()))
    return pdf.bytes()
