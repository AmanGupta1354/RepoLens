"""The look of the PDF report: colours, text styles, pages, and two building blocks that ReportLab does not have.

The text stands in one readable column. The wide margin on its left holds names, step numbers and how serious a
finding is, so a reader can find a place by looking down the margin.
"""

from io import BytesIO

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import BaseDocTemplate, Flowable, Frame, PageTemplate, Paragraph, XPreformatted

from repolens.report.fonts import BOLD, CODE, HEADING, TEXT
from repolens.report.safe_text import show

# The colours of the light theme, on white, because people print this.
INK, MUTED, LINE, EDGE = HexColor("#201b17"), HexColor("#615950"), HexColor("#d5d0c6"), HexColor("#857c72")
TINT, ACCENT = HexColor("#f4f2ec"), HexColor("#7a4f27")
CORAL, AMBER, MINT = HexColor("#ac3427"), HexColor("#7d5200"), HexColor("#23653f")
SEVERITY = {"high": CORAL, "medium": AMBER, "low": MUTED}

WIDTH, HEIGHT = A4
EDGE_SPACE = 50  # left and right of everything
TOP, BOTTOM = 62, 58
MARGIN = 112  # the column on the left of the text
GAP = 16  # between that column and the text
TEXT_WIDTH = WIDTH - 2 * EDGE_SPACE - MARGIN


def style(name: str, size: float, leading: float, font: str = TEXT, color=INK, **more) -> ParagraphStyle:
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading, textColor=color, splitLongWords=1, **more)


BODY = style("body", 10, 15.5, spaceAfter=8, allowWidows=0, allowOrphans=0)
LEAD = style("lead", 12, 18.5, spaceAfter=10, allowWidows=0, allowOrphans=0)
SMALL = style("small", 8.5, 12.5, color=MUTED, spaceAfter=8)
CHAPTER = style("chapter", 34, 38, HEADING, spaceAfter=20, keepWithNext=1)
TITLE = style("title", 18, 23, HEADING, spaceBefore=20, spaceAfter=9, keepWithNext=1)
NAME = style("name", 10.5, 15, BOLD, spaceBefore=8, spaceAfter=3, keepWithNext=1)
LABEL = style("label", 10, 15.5, BOLD)
NUMBER = style("number", 20, 20, HEADING, ACCENT)
CODE_TEXT = style("code", 7.6, 11.6, CODE, backColor=TINT, borderPadding=(7, 8, 7, 8), spaceBefore=11, spaceAfter=17)
SOURCE = style("source", 7.6, 10.6, color=MUTED, leftIndent=24, firstLineIndent=-24, spaceAfter=2.5)


def fit(text: str, look: ParagraphStyle, width: float, smallest: float = 0.75) -> ParagraphStyle:
    """The style, made smaller if its longest word is wider than this. Otherwise the word would break in the middle."""
    longest = max((stringWidth(word, look.fontName, look.fontSize) for word in text.split()), default=0)
    if longest <= width:
        return look
    share = max(width / longest * 0.99, smallest)
    return ParagraphStyle(look.name, look, fontSize=look.fontSize * share, leading=look.leading * share)


class Beside(Flowable):
    """A paragraph with a short label in the margin on its left. With `line`, a line leads down to the next one."""

    def __init__(self, label: str, look: ParagraphStyle, body: Paragraph, line: bool = False):
        super().__init__()
        self.label = Paragraph(label, look) if label else None
        self.body, self.line = body, line
        self.spaceBefore, self.spaceAfter = body.style.spaceBefore, body.style.spaceAfter

    def wrap(self, width, height):
        self.width = width
        _, self.body_height = self.body.wrap(width, height)
        _, self.label_height = self.label.wrap(MARGIN - GAP, height) if self.label else (0, 0)
        self.height = max(self.body_height, self.label_height)
        return width, self.height

    def split(self, width, height):
        self.wrap(width, height)
        parts = self.body.split(width, height) if self.label_height <= height else []
        if len(parts) < 2:
            return []
        first = Beside("", BODY, parts[0], self.line)
        first.label = self.label
        return [first, *(Beside("", BODY, part, self.line) for part in parts[1:])]

    def draw(self):
        self.body.drawOn(self.canv, 0, self.height - self.body_height)
        if self.label:
            self.label.drawOn(self.canv, -MARGIN, self.height - self.label_height)
        if self.line:
            self.canv.setStrokeColor(LINE)
            self.canv.setLineWidth(0.8)
            top = self.height - self.label_height - 7 if self.label else self.height
            self.canv.line(5 - MARGIN, top, 5 - MARGIN, 2 - self.spaceAfter)


def code_block(text: str, first_line: int) -> XPreformatted:
    """Code with its line numbers. A line that is too long goes on below, without a number."""
    room = int((TEXT_WIDTH - 16) / stringWidth("0", CODE, CODE_TEXT.fontSize)) - 6
    lines = text.expandtabs(4).split("\n")
    # The spaces that all lines start with only push the code to the right.
    indent = min((len(line) - len(line.lstrip()) for line in lines if line.strip()), default=0)
    rows = []
    for number, line in enumerate(lines, start=first_line):
        line = "".join(char if char.isprintable() else " " for char in line[indent:].rstrip())
        for start in range(0, max(len(line), 1), room):
            mark = str(number) if start == 0 else ""
            rows.append(f'<font color="{EDGE.hexval()}">{mark:>4}</font>  {show(line[start : start + room], CODE)}')
    return XPreformatted("\n".join(rows), CODE_TEXT)


class Report(BaseDocTemplate):
    """The pages. Headings that carry `entry` = (level, title, key) go into the contents and into the reader's side bar."""

    def __init__(self, target: BytesIO, title: str, footer: str, draw_cover):
        super().__init__(target, pagesize=A4, title=title, author="RepoLens", lang="en")
        self.footer, self.chapter = footer, ""
        plain = {"leftPadding": 0, "rightPadding": 0, "topPadding": 0, "bottomPadding": 0}
        text = Frame(EDGE_SPACE + MARGIN, BOTTOM, TEXT_WIDTH, HEIGHT - TOP - BOTTOM, id="text", **plain)
        half = (WIDTH - 2 * EDGE_SPACE - 24) / 2
        columns = [
            Frame(EDGE_SPACE + side * (half + 24), BOTTOM, half, HEIGHT - TOP - BOTTOM, id=f"column{side}", **plain) for side in (0, 1)
        ]
        full = Frame(EDGE_SPACE, BOTTOM, WIDTH - 2 * EDGE_SPACE, HEIGHT - TOP - BOTTOM, id="full", **plain)
        lying = Frame(EDGE_SPACE, BOTTOM, HEIGHT - 2 * EDGE_SPACE, WIDTH - TOP - BOTTOM, id="lying", **plain)
        self.addPageTemplates([
            PageTemplate("cover", [full], onPage=lambda canvas, _: draw_cover(canvas)),
            PageTemplate("text", [text], onPageEnd=self.draw_edges),
            PageTemplate("full", [full], onPageEnd=self.draw_edges),
            PageTemplate("lying", [lying], onPageEnd=self.draw_edges, pagesize=landscape(A4)),
            PageTemplate("columns", columns, onPageEnd=self.draw_edges),
        ])  # fmt: skip

    def draw_edges(self, canvas, _):
        width, height = canvas._pagesize
        canvas.setFillColor(MUTED)
        canvas.setFont(TEXT, 8)
        canvas.drawString(EDGE_SPACE, height - 36, self.chapter)
        canvas.drawString(EDGE_SPACE, 32, self.footer)
        canvas.drawRightString(width - EDGE_SPACE, 32, str(self.page))

    def beforeDocument(self):
        self.chapter = ""

    def afterFlowable(self, flowable):
        entry = getattr(flowable, "entry", None)
        if not entry:
            return
        level, title, key = entry
        if level == 0:
            self.chapter = title
        self.canv.bookmarkHorizontal(key, 0, self.frame._y + flowable.height + 6)
        self.canv.addOutlineEntry(title, key, level, closed=level > 0)
        self.notify("TOCEntry", (level, show(title), self.page, key))
