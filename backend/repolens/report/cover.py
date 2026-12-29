"""The first page of the PDF report. Its picture is the repository itself: every dot is a file, every line leads to its folder.

So each repository has its own cover, and nothing on it is invented.
"""

import math
import re

from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from repolens.report.fonts import BOLD, HEADING
from repolens.report.layout import EDGE_SPACE, HEIGHT, WIDTH, style
from repolens.report.safe_text import plain, show

NIGHT, STAR, WARM, DIM, THREAD = (HexColor(one) for one in ("#0b0a0a", "#fbe4cf", "#b98f6b", "#aba299", "#463c34"))
MAX_DOTS = 700  # more cannot be told apart. The files come with the most important ones first
RADIUS = WIDTH * 0.44


def make_tree(files: list[dict]) -> dict:
    """Folders as nested dictionaries, with the files as their ends."""
    tree = {}
    for file in files:
        *folders, name = file["path"].split("/")
        place = tree
        for folder in folders:
            place = place.setdefault(folder + "/", {})  # a folder and a file can have the same name
        place[name] = file
    return tree


def place_dots(tree: dict) -> tuple[list[tuple], list[tuple]]:
    """Return the dots (angle, distance, file) and the threads (both of their ends). Folders lie nearer to the middle."""

    def is_file(one: dict) -> bool:
        return isinstance(one.get("path"), str)

    def count(one: dict) -> int:
        return 1 if is_file(one) else sum(count(other) for other in one.values())

    def depth(one: dict) -> int:
        return 0 if is_file(one) else 1 + max((depth(other) for other in one.values()), default=0)

    deepest, dots, threads = max(depth(tree), 1), [], []

    def walk(branch: dict, start: float, width: float, level: int, angle: float) -> None:
        for one in sorted(branch.values(), key=count):
            part = width * count(one) / count(branch)
            middle, far = start + part / 2, RADIUS * ((level + 1) / deepest) ** 0.8
            threads.append((angle, RADIUS * (level / deepest) ** 0.8, middle, far))
            if is_file(one):
                dots.append((middle, far, one))
            else:
                walk(one, start, part, level + 1, middle)
            start += part

    walk(tree, 0.6, 2 * math.pi, 0, 0.6)
    return dots, threads


def draw_stars(canvas: Canvas, files: list[dict], main_parts: set[str], x: float, y: float) -> None:
    def point(angle: float, distance: float) -> tuple[float, float]:
        return x + distance * math.cos(angle), y + distance * math.sin(angle)

    dots, threads = place_dots(make_tree(files[:MAX_DOTS]))
    canvas.setStrokeColor(THREAD)
    canvas.setLineWidth(0.5)
    for angle, near, to_angle, far in threads:
        half = (near + far) / 2
        canvas.bezier(*point(angle, near), *point(angle, half), *point(to_angle, half), *point(to_angle, far))
    for angle, distance, file in sorted(dots, key=lambda dot: dot[2]["path"] in main_parts):
        size = min(1.1 + math.sqrt(file["size"]) / 60, 5)
        if file["path"] in main_parts:
            canvas.setFillColor(STAR)
            for glow, strength in ((size + 6, 0.06), (size + 3, 0.14), (size + 0.6, 1)):
                canvas.setFillAlpha(strength)
                canvas.circle(*point(angle, distance), glow, stroke=0, fill=1)
        else:
            canvas.setFillColor(WARM)
            canvas.circle(*point(angle, distance), size, stroke=0, fill=1)


def draw_logo(canvas: Canvas, x: float, y: float) -> None:
    """The logo of the page: lines of code, and a comet that goes along the middle one."""
    canvas.saveState()
    canvas.translate(x, y)
    canvas.scale(0.9, -0.9)
    canvas.setStrokeColor(HexColor("#7a7067"))
    canvas.setLineWidth(2.4)
    canvas.setLineCap(1)
    canvas.line(3, 4.5, 18, 4.5)
    canvas.line(3, 19.5, 14, 19.5)
    canvas.setFillColor(HexColor("#ebc8a8"))
    tail = canvas.beginPath()
    tail.moveTo(2, 12)
    tail.lineTo(21, 8.6)
    tail.lineTo(21, 15.4)
    tail.close()
    canvas.drawPath(tail, stroke=0, fill=1)
    canvas.setFillColor(HexColor("#f4f0ea"))
    canvas.circle(21.6, 12, 3.6, stroke=0, fill=1)
    canvas.restoreState()


def first_sentence(text: str) -> str:
    return re.split(r"(?<=[a-z0-9)][.!?])\s+(?=[A-Z])", text, maxsplit=1)[0]


def draw_cover(canvas: Canvas, analysis: dict, facts: list[tuple[str, str]]) -> None:
    canvas.saveState()
    canvas.setFillColor(NIGHT)
    canvas.rect(0, 0, WIDTH, HEIGHT, stroke=0, fill=1)
    files = [file for file in analysis["files"] if file["skip_reason"] is None]
    main_parts = {node["path"] for node in (analysis["architecture"] or {"nodes": []})["nodes"]}

    draw_logo(canvas, EDGE_SPACE, HEIGHT - 38)
    white = HexColor("#f4f0ea")
    canvas.setFillColor(white)
    canvas.setFont(BOLD, 12)
    canvas.drawString(EDGE_SPACE + 32, HEIGHT - 53, "RepoLens report")

    room = WIDTH - 2 * EDGE_SPACE
    size = min(54, max(26, 54 * (room - 4) / stringWidth(analysis["name"], HEADING, 54)))  # one line, if it can be read
    blocks = [
        Paragraph(show(analysis["owner"]), style("owner", 12, 18, color=DIM)),
        Paragraph(show(analysis["name"], HEADING), style("cover", size, size * 1.1, HEADING, white, spaceAfter=12)),
    ]
    if analysis["summary"] and analysis["summary"]["overview"]:
        said = first_sentence(analysis["summary"]["overview"][0]["text"])
        blocks.append(Paragraph(plain(said, 13), style("said", 13, 20, color=white, rightIndent=70)))
    y = 128
    for block in reversed(blocks):
        y += block.wrap(room, HEIGHT)[1]
        block.drawOn(canvas, EDGE_SPACE, y - block.height)
        y += 14 if block is blocks[-1] else 6
    if files:
        draw_stars(canvas, files, main_parts, WIDTH * 0.6, y + RADIUS)

    for number, (name, value) in enumerate(facts):
        x = EDGE_SPACE + number * room / len(facts)
        for text, look, at in ((name, style("fact", 8, 11, color=DIM), 78), (value, style("value", 10, 14, BOLD, white), 62)):
            line = Paragraph(show(text), look)
            line.wrap(room / len(facts) - 8, 40)
            line.drawOn(canvas, x, at)
    if files:
        shown = "a file that was read" if len(files) <= MAX_DOTS else f"one of the {MAX_DOTS} most important files"
        note = f"Every dot is {shown}, every line leads to its folder." + (" The bright ones are the main parts." if main_parts else "")
        line = Paragraph(note, style("note", 8, 11, color=DIM))
        line.wrap(room, 20)
        line.drawOn(canvas, EDGE_SPACE, 30)
    canvas.restoreState()
