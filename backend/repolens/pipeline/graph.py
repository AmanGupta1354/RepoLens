"""The analysis pipeline as a LangGraph graph. Each node calls plain functions from other modules."""

import json
from collections.abc import Callable
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from repolens.db import Database
from repolens.ingest.git_fetch import SourceFile, download
from repolens.parsing.graph import Edge, FullRoute, GraphBuilder, RankedFile, rank_files
from repolens.parsing.model import FileFacts
from repolens.parsing.parse import parse_file
from repolens.parsing.repo_map import assign_file_ids, build_repo_map

STAGES = ["download", "parse", "map"]


class State(TypedDict, total=False):
    analysis_id: str
    url: str
    sha: str
    files: list[SourceFile]
    facts: dict[str, FileFacts]
    edges: list[Edge]
    routes: list[FullRoute]
    ranked: list[RankedFile]


def build_pipeline(db: Database):
    def stage(name: str, work: Callable[[State], tuple[State, str]]):
        """Record when a node starts and ends, so the UI can show progress."""

        def node(state: State) -> State:
            db.start_stage(state["analysis_id"], name)
            update, detail = work(state)
            db.finish_stage(state["analysis_id"], name, detail)
            return update

        return node

    def run_download(state: State) -> tuple[State, str]:
        files = download(state["url"], state["sha"])
        save_files(db, state["analysis_id"], files)
        skipped = sum(file.skip_reason is not None for file in files)
        return {"files": files}, f"{len(files) - skipped} files read, {skipped} skipped"

    def run_parse(state: State) -> tuple[State, str]:
        parsed = ((f.path, parse_file(f.path, f.text)) for f in state["files"] if f.text is not None)
        facts = {path: fact for path, fact in parsed if fact is not None}
        save_facts(db, state["analysis_id"], facts)
        count = sum(len(fact.symbols) for fact in facts.values())
        return {"facts": facts}, f"{count} functions, classes and types in {len(facts)} files"

    def run_map(state: State) -> tuple[State, str]:
        texts = {f.path: f.text for f in state["files"] if f.text is not None}
        edges, routes = GraphBuilder(state["facts"], texts).build()
        ranked = rank_files(state["facts"], edges)
        save_graph(db, state["analysis_id"], edges, routes, ranked)
        repo_map = build_repo_map(ranked, state["facts"], edges, routes)
        db.save_artifact(state["analysis_id"], "repo_map", repo_map)
        return {"edges": edges, "routes": routes, "ranked": ranked}, f"{len(edges)} links, {len(routes)} HTTP routes"

    graph = StateGraph(State)
    graph.add_node("download", stage("download", run_download))
    graph.add_node("parse", stage("parse", run_parse))
    graph.add_node("map", stage("map", run_map))
    graph.add_edge(START, "download")
    graph.add_edge("download", "parse")
    graph.add_edge("parse", "map")
    graph.add_edge("map", END)
    return graph.compile()


def save_files(db: Database, analysis_id: str, files: list[SourceFile]) -> None:
    with db.connect() as connection:
        connection.executemany(
            "INSERT INTO files (analysis_id, path, size, text, skip_reason) VALUES (?, ?, ?, ?, ?)",
            [(analysis_id, f.path, f.size, f.text, f.skip_reason) for f in files],
        )


def save_facts(db: Database, analysis_id: str, facts: dict[str, FileFacts]) -> None:
    with db.connect() as connection:
        connection.executemany(
            "UPDATE files SET language = ?, problem = ? WHERE analysis_id = ? AND path = ?",
            [(fact.language, fact.problem, analysis_id, path) for path, fact in facts.items()],
        )
        connection.executemany(
            "INSERT INTO symbols VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(analysis_id, s.path, s.kind, s.name, s.qualname, s.start, s.end) for f in facts.values() for s in f.symbols],
        )


def save_graph(
    db: Database, analysis_id: str, edges: list[Edge], routes: list[FullRoute], ranked: list[RankedFile]
) -> None:
    ids = assign_file_ids(ranked)
    with db.connect() as connection:
        connection.executemany(
            "INSERT INTO edges VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(analysis_id, e.src, e.dst, e.kind, e.exact, e.line, e.src_symbol, e.dst_symbol, e.detail) for e in edges],
        )
        connection.executemany(
            "INSERT INTO routes VALUES (?, ?, ?, ?, ?, ?)",
            [(analysis_id, r.path, r.method, r.url, r.handler, r.line) for r in routes],
        )
        connection.executemany(
            "UPDATE files SET file_id = ?, score = ?, reasons = ? WHERE analysis_id = ? AND path = ?",
            [(ids[r.path], r.score, json.dumps(r.reasons), analysis_id, r.path) for r in ranked],
        )
