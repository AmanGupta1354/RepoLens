"""Draws the architecture diagram into the PDF report.

The page draws its diagram with Mermaid, which needs a browser. This is a small layout of our own for the same boxes and
arrows. Who uses others stands on the left, who is used stands on the right:

1. Every box gets a column: one further right than the last box that uses it.
2. An arrow that passes a column gets an invisible stop there, so that it goes between the boxes and not through them.
3. Boxes and stops are sorted by the height of their neighbours. That removes most crossings.
"""

from collections.abc import Callable
from statistics import mean

import networkx as nx
from reportlab.platypus import Flowable, Paragraph

from repolens.architecture.compiler import clean, short_path
from repolens.report.fonts import BOLD, CODE
from repolens.report.layout import BOTTOM, CORAL, EDGE, HEIGHT, INK, MUTED, TINT, TOP, WIDTH, fit, style
from repolens.report.safe_text import show

MAX_UPRIGHT = 4  # more columns than this need a page that lies on its side
SMALLEST = 0.75  # a drawing that would have to be smaller than this gets a page of its own
BOX_GAP, STOP_HEIGHT, PADDING = 11, 7, 6
LABEL = style("box", 8, 10, BOLD)
PATH = style("path", 5.8, 7.6, CODE, MUTED)
GROUP = style("group", 7, 9, color=MUTED)


def choose_columns(names: list[str], arrows: list[tuple[str, str]]) -> dict[str, int]:
    graph = nx.DiGraph()
    graph.add_nodes_from(names)
    graph.add_edges_from((a, b) for a, b in arrows if a != b)
    while not nx.is_directed_acyclic_graph(graph):  # in a circle nobody is first, so ignore its last arrow
        graph.remove_edge(*nx.find_cycle(graph)[-1][:2])
    column = {name: number for number, names in enumerate(nx.topological_generations(graph)) for name in names}
    for name in names:  # a box that nobody uses stands next to the first one that it uses
        if graph.out_degree(name) and not graph.in_degree(name):
            column[name] = min(column[other] for other in graph.successors(name)) - 1
    return column


def add_stops(arrows: list[tuple[str, str]], column: dict[str, int]) -> list[list]:
    """Each arrow as the list of what it touches: its first box, its stops, its last box."""
    paths = []
    for a, b in arrows:
        step = 1 if column[a] <= column[b] else -1
        paths.append([a, *((a, b, place) for place in range(column[a] + step, column[b], step)), b])
    return paths


def crossings(columns: list[list], links: set[tuple]) -> int:
    at = {item: place for items in columns for place, item in enumerate(items)}
    number = {item: index for index, items in enumerate(columns) for item in items}
    pairs = [sorted(link, key=number.get) for link in links if number[link[0]] != number[link[1]]]
    return sum(
        number[a] == number[c] and (at[a] - at[c]) * (at[b] - at[d]) < 0
        for index, (a, b) in enumerate(pairs)
        for c, d in pairs[:index]
    )


def sort_columns(columns: list[list], links: set[tuple], group: dict[str, str]) -> list[list]:
    """Go through the columns to and fro, and keep the order with the fewest crossings. Boxes of a group stay together."""
    near = {}
    for a, b in links:
        near.setdefault(a, set()).add(b)
        near.setdefault(b, set()).add(a)
    best, fewest = columns, crossings(columns, links)
    columns = [list(items) for items in columns]
    for turn in range(12):
        numbers = range(1, len(columns)) if turn % 2 == 0 else range(len(columns) - 2, -1, -1)
        for number in numbers:
            beside = columns[number - 1 if turn % 2 == 0 else number + 1]
            height = {item: (place + 0.5) / len(beside) for place, item in enumerate(beside)}
            old = {item: (place + 0.5) / len(columns[number]) for place, item in enumerate(columns[number])}
            wish = {
                item: mean([height[other] for other in near.get(item, ()) if other in height] or [old[item]]) for item in old
            }
            families = {}
            for item in old:
                families.setdefault(group.get(item, item), []).append(item)
            order = sorted(families.values(), key=lambda items: mean(wish[item] for item in items))
            columns[number] = [item for items in order for item in sorted(items, key=wish.get)]
        if (count := crossings(columns, links)) < fewest:
            best, fewest = [list(items) for items in columns], count
    return best


class Diagram(Flowable):
    """`findings` counts the findings of each file. `address` makes the web address of a file."""

    def __init__(self, diagram: dict, findings: dict[str, int], address: Callable[[dict], str]):
        super().__init__()
        self.nodes = {node["id"]: node for node in diagram["nodes"]}
        self.findings, self.address = findings, address
        self.arrows = [arrow for arrow in diagram["arrows"] if arrow["source"] != arrow["target"]]
        ends = [(arrow["source"], arrow["target"]) for arrow in self.arrows]
        column = choose_columns(list(self.nodes), ends)
        self.paths = add_stops(ends, column)
        columns = [[] for _ in range(max(column.values()) + 1)]
        for name, number in column.items():
            columns[number].append(name)
        for a, *stops, b in self.paths:
            for stop in stops:
                columns[stop[2]].append(stop)
        links = {link for path in self.paths for link in zip(path, path[1:], strict=False)}
        groups = {name: clean(node["group"]) for name, node in self.nodes.items()}
        self.columns, self.groups = sort_columns(columns, links, groups), groups

    @property
    def is_wide(self) -> bool:
        return len(self.columns) > MAX_UPRIGHT

    def wrap(self, width, height):
        """Find the place of every box: `self.boxes[name]` is (x, y, height), measured from the top."""
        count = len(self.columns)
        gap = min(46, width * 0.32 / max(count - 1, 1))
        self.box_width = min(150, (width - gap * (count - 1)) / count)
        if count > 1:
            gap = min(90, (width - self.box_width * count) / (count - 1))
        left = (width - self.box_width * count - gap * (count - 1)) / 2
        self.texts, self.boxes, self.titles, heights = {}, {}, [], []
        for number, items in enumerate(self.columns):
            x, y, group = left + number * (self.box_width + gap), 0, None
            for item in items:
                if item not in self.nodes:
                    self.boxes[item] = (x, y, STOP_HEIGHT)
                    y, group = y + STOP_HEIGHT + BOX_GAP / 2, None
                    continue
                if self.groups[item] != group and (group := self.groups[item]):
                    title = Paragraph(show(group), GROUP)
                    y += title.wrap(self.box_width, height)[1] + 2 + (4 if y else 0)
                    self.titles.append((number, title, x, y - 2))
                node = self.nodes[item]
                label, path, room = clean(node["label"]), clean(short_path(node["path"])), self.box_width - 2 * PADDING
                texts = [Paragraph(show(label), fit(label, LABEL, room)), Paragraph(show(path, CODE), fit(path, PATH, room))]
                tall = sum(text.wrap(room, height)[1] for text in texts) + 2 * PADDING - 1
                self.texts[item], self.boxes[item] = texts, (x, y, tall)
                y += tall + BOX_GAP
            heights.append(y - BOX_GAP)
        self.full_height = max(heights)
        self.shift = [(self.full_height - tall) / 2 for tall in heights]  # every column stands in the middle
        for number, items in enumerate(self.columns):
            for item in items:
                x, y, tall = self.boxes[item]
                self.boxes[item] = (x, y + self.shift[number], tall)
        self.scale = min(1, height / self.full_height)
        whole_page = (WIDTH if self.is_wide else HEIGHT) - TOP - BOTTOM
        if self.scale < SMALLEST and height < whole_page - 1:
            self.scale = 1  # too tall for what is left of this page, so ReportLab goes on to the next one
        self.width, self.height = width, self.full_height * self.scale
        return self.width, self.height

    def ends_of_arrows(self) -> dict[tuple[int, str], float]:
        """The height at which each arrow leaves or reaches a box. Arrows share a side in the order of their other ends."""
        sides = {}
        for index, path in enumerate(self.paths):
            forward = self.boxes[path[0]][0] <= self.boxes[path[-1]][0]
            for name, other, right in ((path[0], path[1], forward), (path[-1], path[-2], not forward)):
                sides.setdefault((name, right), []).append((self.boxes[other][1] + self.boxes[other][2] / 2, index, name))
        places = {}
        for (name, _), found in sides.items():
            _, y, tall = self.boxes[name]
            for place, (_, index, _) in enumerate(sorted(found)):
                places[index, name] = y + tall * (place + 1) / (len(found) + 1)
        return places

    def draw(self):
        canvas, top, ends = self.canv, self.full_height, self.ends_of_arrows()
        canvas.translate(self.width * (1 - self.scale) / 2, 0)
        canvas.scale(self.scale, self.scale)
        for index, (arrow, path) in enumerate(zip(self.arrows, self.paths, strict=True)):
            canvas.setStrokeColor(EDGE)
            canvas.setFillColor(EDGE)
            canvas.setLineWidth(0.8)
            canvas.setDash(*([] if arrow["exact"] else [3, 2]))
            first, last = self.boxes[path[0]], self.boxes[path[-1]]
            way = 1 if first[0] <= last[0] else -1
            x, y = first[0] + (self.box_width if way > 0 else 0), top - ends[index, path[0]]
            line = canvas.beginPath()
            line.moveTo(x, y)
            for item in path[1:]:
                box = self.boxes[item]
                is_stop = item not in self.nodes
                to_x = box[0] + (0 if way > 0 else self.box_width) - (0 if is_stop else 4 * way)
                to_y = top - (box[1] + box[2] / 2 if is_stop else ends[index, item])
                bend = (to_x - x) / 2
                line.curveTo(x + bend, y, to_x - bend, to_y, to_x, to_y)
                x, y = to_x, to_y
                if is_stop:  # straight through the column
                    x += self.box_width * way
                    line.lineTo(x, y)
            canvas.drawPath(line)
            canvas.setDash()
            head = canvas.beginPath()
            head.moveTo(x + 4 * way, y)
            head.lineTo(x - 1.5 * way, y + 2.6)
            head.lineTo(x - 1.5 * way, y - 2.6)
            head.close()
            canvas.drawPath(head, stroke=0, fill=1)

        for number, title, x, y in self.titles:
            title.drawOn(canvas, x, top - y - self.shift[number])
        for name, (label, path) in self.texts.items():
            x, y, tall = self.boxes[name]
            found = self.findings.get(self.nodes[name]["path"], 0)
            canvas.setFillColor(TINT)
            canvas.setStrokeColor(CORAL if found else INK)
            canvas.setLineWidth(1.1 if found else 0.6)
            canvas.roundRect(x, top - y - tall, self.box_width, tall, 2.5, stroke=1, fill=1)
            label.drawOn(canvas, x + PADDING, top - y - PADDING + 1 - label.height)
            path.drawOn(canvas, x + PADDING, top - y - PADDING + 1 - label.height - path.height)
            if found:  # the number too, because colour alone is not enough
                canvas.setFillColor(CORAL)
                canvas.circle(x + self.box_width - 2, top - y - 2, 6, stroke=0, fill=1)
                canvas.setFillColor("white")
                canvas.setFont(BOLD, 7)
                canvas.drawCentredString(x + self.box_width - 2, top - y - 4.5, str(found))
            canvas.linkURL(self.address(self.nodes[name]), (x, top - y - tall, x + self.box_width, top - y), relative=1)
