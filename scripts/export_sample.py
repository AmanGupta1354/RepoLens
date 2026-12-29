"""Saves one finished analysis of RepoLens as the sample report of the web page.

python scripts/export_sample.py <analysis id>

The page must show only real results, so nothing in these files is written by hand. The background and the
picture on the start page come from the same analysis.
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
sys.path.insert(0, str(ROOT / "backend"))

from repolens.api.analyses import load_results  # noqa: E402
from repolens.db import Database  # noqa: E402
from repolens.parsing.graph import is_test  # noqa: E402

GRAPH_FILES = 50
GRAPH_LINKS = 78
PICTURE_NODES = 7
PICTURE_FILES = 9
PRIVATE = "eval/expected/"  # answer keys of the evaluation: they must not be copied to another place
OLD_SAMPLE = "frontend/public/sample/"  # with the earlier sample inside, each new one would be bigger than the last


def neighbours(links: set[tuple[str, str]]) -> Counter[str]:
    return Counter(path for link in links for path in link)


def without_dead_ends(links: set[tuple[str, str]]) -> set[tuple[str, str]]:
    """A comet that reaches a file must be able to go on, so every file needs two links."""
    while True:
        count = neighbours(links)
        kept = {link for link in links if count[link[0]] > 1 and count[link[1]] > 1}
        if kept == links:
            return kept
        links = kept


def is_connected(links: set[tuple[str, str]]) -> bool:
    paths = {path for link in links for path in link}
    seen, waiting = set(), [min(paths)]
    while waiting:
        path = waiting.pop()
        if path not in seen:
            seen.add(path)
            waiting += [b if a == path else a for a, b in links if path in (a, b)]
    return seen == paths


def choose_graph(paths: list[str], links: set[tuple[str, str]]) -> dict:
    """The most important files and enough of their links to look like a network and not like a knot."""
    chosen: set[tuple[str, str]] = set()
    for size in range(GRAPH_FILES, len(paths) + 1):
        inside = set(paths[:size])
        chosen = without_dead_ends({link for link in links if inside.issuperset(link)})
        if len(neighbours(chosen)) >= GRAPH_FILES:
            break
    for link in sorted(chosen, key=lambda link: -min(neighbours(chosen)[path] for path in link)):
        count = neighbours(chosen)
        if len(chosen) > GRAPH_LINKS and min(count[link[0]], count[link[1]]) > 2 and is_connected(chosen - {link}):
            chosen = chosen - {link}
    files = [path for path in paths if path in neighbours(chosen)]
    return {"files": files, "links": sorted([files.index(a), files.index(b)] for a, b in chosen)}


def choose_picture(analysis: dict) -> dict:
    """One finding, its box in the diagram with the boxes around it, and the files."""
    nodes = {node["path"]: node for node in analysis["architecture"]["nodes"]}
    open_findings = [finding for finding in analysis["review"]["findings"] if finding["label"] != "REJECTED"]
    traced = next(finding for finding in open_findings if finding["verified"] and finding["path"] in nodes)
    arrows = [(arrow["source"], arrow["target"]) for arrow in analysis["architecture"]["arrows"]]

    ids = [nodes[traced["path"]]["id"]]
    for known in ids:  # grows while it is read: first the direct neighbours, then theirs
        ids += [b if a == known else a for a, b in arrows if known in (a, b) and (b if a == known else a) not in ids]
        ids = list(dict.fromkeys(ids))
    ids = ids[:PICTURE_NODES]
    by_id = {node["id"]: node for node in nodes.values()}
    ranked = [file["path"] for file in analysis["files"] if file["file_id"] and not is_test(file["path"])]
    paths = [by_id[one]["path"] for one in ids]
    paths += [path for path in ranked if path not in paths]
    keep = ("path", "start", "end", "title", "severity")
    others = [finding for finding in open_findings if finding is not traced]
    return {
        "finding": {key: traced[key] for key in keep},
        "others": [{key: finding[key] for key in keep} for finding in others[:3]],
        "files": paths[:PICTURE_FILES],
        "nodes": [{"path": by_id[one]["path"], "label": by_id[one]["label"]} for one in ids],
        "links": [[ids.index(a), ids.index(b)] for a, b in arrows if a in ids and b in ids],
    }


def write(path: Path, content: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    path.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"{path.relative_to(ROOT).as_posix()}: {len(text) // 1024} KB")


def main(analysis_id: str) -> int:
    db = Database(ROOT / "data" / "repolens.db")
    analysis = load_results(db, analysis_id)
    if analysis["status"] != "complete" or analysis["name"].lower() != "repolens":
        print("The sample must be a complete analysis of RepoLens itself.")
        return 1
    if PRIVATE in json.dumps([analysis[part] for part in ("summary", "architecture", "explanation", "review")]):
        print("This analysis cites an answer key of the evaluation. Choose another one.")
        return 1

    analysis["files"] = [file for file in analysis["files"] if not file["path"].startswith((PRIVATE, OLD_SAMPLE))]
    ranked = [file["path"] for file in analysis["files"] if file["file_id"] and not is_test(file["path"])]
    with db.connect() as connection:
        rows = connection.execute("SELECT DISTINCT src, dst FROM edges WHERE analysis_id = ?", (analysis_id,)).fetchall()
    links = {tuple(sorted((row["src"], row["dst"]))) for row in rows if row["src"] != row["dst"]}

    write(FRONTEND / "public" / "sample" / "report.json", analysis)
    write(FRONTEND / "public" / "sample" / "files.json", {f["path"]: db.file(analysis_id, f["path"]) for f in analysis["files"]})
    write(FRONTEND / "src" / "data" / "repolens.json", {
        "commit": analysis["commit_sha"],
        "graph": choose_graph(ranked, links),
        "picture": choose_picture(analysis),
    })  # fmt: skip
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
