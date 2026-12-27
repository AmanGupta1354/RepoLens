"""The analysis pipeline as a LangGraph graph. Each node calls plain functions from other modules.

download -> parse -> map -> index -+-> vectors ------------------+-> end
                                   +-> notes -+-> summary -------+
                                              +-> architecture --+

LangGraph waits for all parallel nodes before it takes the next step, so notes and what follows
form a small graph of their own. Otherwise the summary would wait for the slow vectors.
"""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from repolens.architecture.architect import DiagramRejected, draw_architecture, list_links
from repolens.db import Database
from repolens.ingest.git_fetch import SourceFile, download
from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.router import AllModelsFailed, LlmRouter
from repolens.parsing.graph import Edge, FullRoute, GraphBuilder, RankedFile, rank_files
from repolens.parsing.model import FileFacts
from repolens.parsing.parse import parse_file
from repolens.parsing.repo_map import assign_file_ids, build_repo_map
from repolens.pipeline.save import save_facts, save_files, save_graph, save_notes
from repolens.search.chunks import Chunk
from repolens.search.index import index_meaning, index_words
from repolens.search.vectors import VectorStore
from repolens.summary.notes import write_notes
from repolens.summary.summary import SummaryRejected, write_summary

log = logging.getLogger("repolens")

STAGES = ["download", "parse", "map", "index", "vectors", "notes", "summary", "architecture"]
OPTIONAL = {"vectors", "notes", "summary", "architecture"}  # if one of these fails, the rest is still useful
MAP_TOKENS = 8000


class State(TypedDict, total=False):
    analysis_id: str
    url: str
    sha: str
    budget: Budget
    embedding_budget: Budget
    files: list[SourceFile]
    texts: dict[str, str]
    facts: dict[str, FileFacts]
    edges: list[Edge]
    routes: list[FullRoute]
    ranked: list[RankedFile]
    chunks: list[tuple[int, Chunk]]
    notes: dict[str, str]


@dataclass
class Outcome:
    detail: str  # shown to the user
    update: State = field(default_factory=dict)
    status: str = "done"  # or "partial", when some of the work could not be done


def build_pipeline(db: Database, router: LlmRouter, vectors: VectorStore):
    def stage(name: str, work: Callable[[State], Outcome]):
        """Record when a node starts and ends, so the UI can show progress."""

        def node(state: State) -> State:
            db.start_stage(state["analysis_id"], name)
            try:
                outcome = work(state)
            except (AllModelsFailed, BudgetExhausted, SummaryRejected, DiagramRejected) as error:
                outcome = Outcome(str(error), status="failed")
            except Exception:
                if name not in OPTIONAL:
                    raise
                log.exception("Stage %s failed", name)
                outcome = Outcome("Something went wrong inside RepoLens. See the server log.", status="failed")
            db.finish_stage(state["analysis_id"], name, outcome.detail, outcome.status)
            return outcome.update

        return node

    def run_download(state: State) -> Outcome:
        files = download(state["url"], state["sha"])
        save_files(db, state["analysis_id"], files)
        texts = {file.path: file.text for file in files if file.text is not None}
        return Outcome(f"{len(texts)} files read, {len(files) - len(texts)} skipped", {"files": files, "texts": texts})

    def run_parse(state: State) -> Outcome:
        parsed = {path: parse_file(path, text) for path, text in state["texts"].items()}
        facts = {path: fact for path, fact in parsed.items() if fact is not None}
        save_facts(db, state["analysis_id"], facts)
        count = sum(len(fact.symbols) for fact in facts.values())
        return Outcome(f"{count} functions, classes and types in {len(facts)} files", {"facts": facts})

    def run_map(state: State) -> Outcome:
        edges, routes = GraphBuilder(state["facts"], state["texts"]).build()
        ranked = rank_files(state["facts"], edges)
        save_graph(db, state["analysis_id"], edges, routes, ranked)
        return Outcome(
            f"{len(edges)} links, {len(routes)} HTTP routes", {"edges": edges, "routes": routes, "ranked": ranked}
        )

    def run_index(state: State) -> Outcome:
        ranked = [file.path for file in state["ranked"]]
        chunks = index_words(db, state["analysis_id"], state["sha"], state["texts"], state["facts"], ranked)
        return Outcome(f"{len(chunks)} pieces of code and text", {"chunks": chunks})

    def run_vectors(state: State) -> Outcome:
        chunks = state["chunks"]
        done, wanted, problem = index_meaning(
            db, router, vectors, state["embedding_budget"], state["analysis_id"], chunks
        )
        if problem:
            return Outcome(f"{done} of {wanted} pieces done. {problem} Word search covers the rest.", status="partial")
        if done < len(chunks):
            return Outcome(f"The {done} most important pieces. Word search covers all {len(chunks)}.")
        return Outcome(f"All {done} pieces")

    def run_notes(state: State) -> Outcome:
        ids = assign_file_ids(state["ranked"])
        notes, problem = write_notes(router, state["budget"], ids, state["texts"])
        save_notes(db, state["analysis_id"], notes)
        detail = f"{len(notes)} of {len(ids)} code files described"
        if problem:
            return Outcome(f"{detail}. {problem}", {"notes": notes}, "partial" if notes else "failed")
        return Outcome(detail, {"notes": notes})

    def repo_map_of(state: State) -> str:
        return build_repo_map(
            state["ranked"], state["facts"], state["edges"], state["routes"], MAP_TOKENS, state.get("notes")
        )

    def run_summary(state: State) -> Outcome:
        repo = state["url"].removeprefix("https://github.com/").removesuffix(".git")
        ids = assign_file_ids(state["ranked"])
        summary, dropped = write_summary(router, state["budget"], repo, repo_map_of(state), ids, state["texts"])
        db.save_artifact(state["analysis_id"], "summary", json.dumps(summary))
        count = sum(len(items) for items in summary.values())
        return Outcome(f"{count} statements with a source" + (f", {dropped} without one dropped" if dropped else ""))

    def run_architecture(state: State) -> Outcome:
        ids = assign_file_ids(state["ranked"])
        links = list_links(ids, state["edges"])
        if not links:
            return Outcome("No links between code files were found, so there is nothing to draw")
        diagram, not_in_code, without_box = draw_architecture(
            router, state["budget"], repo_map_of(state), links, ids, state["edges"]
        )
        db.save_artifact(state["analysis_id"], "architecture", json.dumps(diagram))
        detail = f"{len(diagram['nodes'])} files, {len(diagram['arrows'])} arrows found in the code"
        if not_in_code:
            detail += f". Dropped {not_in_code} that are not in the code"
        if without_box:
            detail += f". Left out {without_box} to files that are not on the diagram"
        return Outcome(detail)

    explain = StateGraph(State)
    explain.add_node("notes", stage("notes", run_notes))
    explain.add_node("summary", stage("summary", run_summary))
    explain.add_edge(START, "notes")
    explain.add_edge("notes", "summary")
    explain.add_edge("summary", END)
    explain.add_node("architecture", stage("architecture", run_architecture))
    explain.add_edge("notes", "architecture")
    explain.add_edge("architecture", END)

    graph = StateGraph(State)
    graph.add_node("download", stage("download", run_download))
    graph.add_node("parse", stage("parse", run_parse))
    graph.add_node("map", stage("map", run_map))
    graph.add_node("index", stage("index", run_index))
    graph.add_node("vectors", stage("vectors", run_vectors))
    graph.add_node("explain", explain.compile())
    graph.add_edge(START, "download")
    graph.add_edge("download", "parse")
    graph.add_edge("parse", "map")
    graph.add_edge("map", "index")
    graph.add_edge("index", "vectors")
    graph.add_edge("index", "explain")
    graph.add_edge("vectors", END)
    graph.add_edge("explain", END)
    return graph.compile()
