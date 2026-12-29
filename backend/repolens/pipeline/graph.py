"""The analysis pipeline as a LangGraph graph. Each node calls plain functions from other modules.

download -> secrets -> parse -> map -> index -+-> vectors ---------------------------------------+-> end
                                              +-> notes -+-> explanation --+-> summary -+-> verify -+
                                                         +-> architecture -+-> review --+
                                                         +-> scan ---------+

LangGraph waits for all parallel nodes before it takes the next step, so everything but the
vectors forms a small graph of its own. Otherwise the texts would wait for the slow vectors.
The summary comes after the explanation, because it is written from its chapters. The review comes late as
well: by then the router knows which models are down, and wastes no calls on them. The check comes last and
gets all calls that are left.
"""

import json
import logging
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from repolens.architecture.architect import DiagramRejected, draw_architecture, list_links
from repolens.db import Database
from repolens.explanation.explain import explain
from repolens.explanation.outline import plan_chapters
from repolens.explanation.topics import choose_code, topics_from_folders
from repolens.ingest.git_fetch import SourceFile, download
from repolens.llm.budget import Budget, BudgetExhausted
from repolens.llm.router import AllModelsFailed, LlmRouter
from repolens.parsing.graph import Edge, FullRoute, GraphBuilder, RankedFile, is_test, rank_files
from repolens.parsing.model import FileFacts
from repolens.parsing.parse import parse_file
from repolens.parsing.repo_map import assign_file_ids, build_repo_map
from repolens.pipeline.save import save_facts, save_files, save_graph, save_notes
from repolens.review.finding import NOT_CHECKED, UNSURE, Finding
from repolens.review.result import combine, describe_review
from repolens.review.reviewer import Review, review_code
from repolens.review.scanners import ScannerReport, count, run_scanners
from repolens.review.secrets import hide_secrets
from repolens.review.verifier import verify_findings, why_not_checked
from repolens.search.chunks import Chunk
from repolens.search.index import index_meaning, index_words
from repolens.search.vectors import VectorStore
from repolens.summary.material import collect
from repolens.summary.notes import write_notes
from repolens.summary.summary import SummaryRejected, write_summary

log = logging.getLogger("repolens")

STAGES = [
    "download", "secrets", "parse", "map", "index", "vectors", "notes", "explanation", "architecture", "scan", "summary",
    "review", "verify",
]  # fmt: skip
# If one of these fails, the rest is still useful. Hiding secrets is not optional: nothing may continue without it.
OPTIONAL = {"vectors", "notes", "explanation", "architecture", "scan", "summary", "review", "verify"}
MAP_TOKENS = 8000


class Cancelled(Exception):
    """Somebody stopped the analysis."""


class State(TypedDict, total=False):
    analysis_id: str
    url: str
    sha: str
    budget: Budget
    embedding_budget: Budget
    files: list[SourceFile]
    texts: dict[str, str]  # without secrets
    facts: dict[str, FileFacts]
    edges: list[Edge]
    routes: list[FullRoute]
    ranked: list[RankedFile]
    chunks: list[tuple[int, Chunk]]
    notes: dict[str, str]
    chapters: list[dict]  # of the explanation
    secrets: list[Finding]
    scanned: list[Finding]
    scanners: list[ScannerReport]
    review: Review
    findings: list[Finding]  # from the review and the scanners together


@dataclass
class Outcome:
    detail: str  # shown to the user
    update: State = field(default_factory=dict)
    status: str = "done"  # or "partial", when some of the work could not be done


def build_pipeline(
    db: Database, router: LlmRouter, vectors: VectorStore, fetch: Callable[[str, str], list[SourceFile]] | None = None
):
    """The evaluation passes its own `fetch`, because its test repositories are folders and not on GitHub."""

    def stage(name: str, work: Callable[[State], Outcome]):
        """Record when a node starts and ends, so the UI can show progress."""

        def node(state: State) -> State:
            if state["budget"].ended:
                raise Cancelled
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
            if state["budget"].ended:  # it may have failed only because it was stopped
                raise Cancelled
            db.finish_stage(state["analysis_id"], name, outcome.detail, outcome.status)
            return outcome.update

        return node

    def run_download(state: State) -> Outcome:
        files = (fetch or download)(state["url"], state["sha"])
        read = sum(file.text is not None for file in files)
        return Outcome(f"{read} files read, {len(files) - read} skipped", {"files": files})

    def run_secrets(state: State) -> Outcome:
        """Nothing is saved before this, so a secret never reaches the database."""
        raw = {file.path: file.text for file in state["files"] if file.text is not None}
        texts, secrets, gitleaks = hide_secrets(raw)
        for file in state["files"]:
            file.text = texts.get(file.path)
        save_files(db, state["analysis_id"], state["files"])
        detail = f"{count(len(secrets), 'line')} with a possible secret, hidden from here on"
        if gitleaks.status != "done":
            detail += f". Gitleaks: {gitleaks.detail}"
        update = {"texts": texts, "secrets": secrets, "scanners": [gitleaks]}
        return Outcome(detail, update, "partial" if gitleaks.status == "failed" else "done")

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

    def name_of(state: State) -> str:
        return state["url"].removeprefix("https://github.com/").removesuffix(".git")

    def repo_map_of(state: State) -> str:
        return build_repo_map(
            state["ranked"], state["facts"], state["edges"], state["routes"], MAP_TOKENS, state.get("notes")
        )

    def run_summary(state: State) -> Outcome:
        material = collect(assign_file_ids(state["ranked"]), state["texts"])
        summary, dropped, problem = write_summary(
            router, state["budget"], name_of(state), repo_map_of(state), material, state.get("chapters", []), state["texts"]
        )
        db.save_artifact(state["analysis_id"], "summary", json.dumps(summary))
        detail = f"{sum(len(part) for part in summary.values() if isinstance(part, list))} statements with a source"
        if dropped:
            detail += f", {dropped} without one dropped"
        if problem:
            return Outcome(f"{detail}. The technical part is missing. {problem}", status="partial")
        return Outcome(detail)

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

    def run_explanation(state: State) -> Outcome:
        ranked, ids = [file.path for file in state["ranked"]], assign_file_ids(state["ranked"])
        if not any(state["texts"][path].strip() for path in ranked):
            return Outcome("No code files were found, so there is nothing to explain")
        material = collect(ids, state["texts"])
        try:
            about, topics = plan_chapters(router, state["budget"], name_of(state), repo_map_of(state), material, ids)
        except AllModelsFailed as error:
            log.warning("No chapters were planned: %s", error)
            about, topics = "", []
        topics = topics or topics_from_folders(ranked)
        code = choose_code(topics, ranked, state["edges"], state["texts"])
        result = explain(router, state["budget"], topics, code, ids, state["edges"], about)
        if result.topics:
            content = json.dumps({"topics": result.topics, "missing": result.missing})
            db.save_artifact(state["analysis_id"], "explanation", content)
        paragraphs = sum(len(section["paragraphs"]) for topic in result.topics for section in topic["sections"])
        detail = f"{count(paragraphs, 'paragraph')} in {count(len(result.topics), 'chapter')}"
        if result.dropped:
            detail += f". Dropped {result.dropped} that did not match the code"
        if result.missing:
            detail += f". {result.problem or 'Some chapters have no text that matches the code.'}"
            return Outcome(detail, {"chapters": result.topics}, "partial" if result.topics else "failed")
        return Outcome(detail, {"chapters": result.topics})

    def save_review(state: State, findings: list[Finding], scanners: list[ScannerReport], review: Review) -> None:
        db.save_artifact(state["analysis_id"], "review", json.dumps(describe_review(findings, scanners, review)))

    def run_scan(state: State) -> Outcome:
        code = {path: text for path, text in state["texts"].items() if not is_test(path)}
        findings, reports = run_scanners(code)
        scanned, scanners = [*state["secrets"], *findings], [*state["scanners"], *reports]
        # Shown until the review is ready, and kept if the review fails.
        nothing_read = Review(not_reviewed=list(state["facts"]))
        save_review(state, combine(nothing_read, scanned, state["texts"]), scanners, nothing_read)
        detail = ". ".join(f"{report.name}: {report.detail}" for report in reports)
        failed = any(report.status == "failed" for report in reports)
        return Outcome(detail, {"scanned": scanned, "scanners": scanners}, "partial" if failed else "done")

    def run_review(state: State) -> Outcome:
        ids, scanned, texts = assign_file_ids(state["ranked"]), state.get("scanned", state["secrets"]), state["texts"]
        review = review_code(router, state["budget"], ids, state["facts"], state["edges"], texts, scanned)
        findings = combine(review, scanned, texts)
        save_review(state, findings, state["scanners"], review)
        update = {"review": review, "findings": findings}
        read = len(review.reviewed) + len(review.partly_reviewed)
        detail = f"{count(len(review.findings), 'problem')} reported in {count(read, 'file')}"
        if review.dropped:
            detail += f". Dropped {review.dropped.total()} without exact evidence"
        if review.problem:
            return Outcome(f"{detail}. {review.problem}", update, "partial" if read else "failed")
        return Outcome(detail, update)

    def run_verify(state: State) -> Outcome:
        if "findings" not in state:
            return Outcome("There is nothing to check, because the review did not finish", status="failed")
        wanted = sum(why_not_checked(finding) is None for finding in state["findings"])
        if not wanted:
            return Outcome("There was nothing to check")
        result = verify_findings(
            router, state["budget"], state["findings"], state["facts"], state["edges"], state["texts"]
        )
        save_review(state, result.findings, state["scanners"], state["review"])
        verdicts = Counter(finding.check.verdict for finding in result.findings if finding.check)
        checked = verdicts.total() - verdicts[NOT_CHECKED]
        rejected = sum(finding.label == "REJECTED" for finding in result.findings)
        detail = f"{checked} of {count(wanted, 'finding')} checked by a second model, {rejected} rejected"
        if verdicts[UNSURE]:
            detail += f", {verdicts[UNSURE]} undecided"
        if result.problem:
            return Outcome(f"{detail}. {result.problem}", status="partial" if checked else "failed")
        return Outcome(detail)

    # The part that needs the language models.
    writing = StateGraph(State)
    writing.add_node("notes", stage("notes", run_notes))
    writing.add_node("explanation", stage("explanation", run_explanation))
    writing.add_edge(START, "notes")
    writing.add_edge("notes", "explanation")
    writing.add_node("architecture", stage("architecture", run_architecture))
    writing.add_edge("notes", "architecture")
    writing.add_node("scan", stage("scan", run_scan))
    writing.add_node("review", stage("review", run_review))
    writing.add_edge("notes", "scan")  # not beside the notes: the explanation would then wait for a slow scan
    writing.add_edge(["explanation", "architecture", "scan"], "review")
    writing.add_node("verify", stage("verify", run_verify))
    writing.add_node("summary", stage("summary", run_summary))
    writing.add_edge(["explanation", "architecture", "scan"], "summary")
    writing.add_edge(["review", "summary"], "verify")
    writing.add_edge("verify", END)

    graph = StateGraph(State)
    graph.add_node("download", stage("download", run_download))
    graph.add_node("secrets", stage("secrets", run_secrets))
    graph.add_node("parse", stage("parse", run_parse))
    graph.add_node("map", stage("map", run_map))
    graph.add_node("index", stage("index", run_index))
    graph.add_node("vectors", stage("vectors", run_vectors))
    graph.add_node("writing", writing.compile())
    graph.add_edge(START, "download")
    graph.add_edge("download", "secrets")
    graph.add_edge("secrets", "parse")
    graph.add_edge("parse", "map")
    graph.add_edge("map", "index")
    graph.add_edge("index", "vectors")
    graph.add_edge("index", "writing")
    graph.add_edge("vectors", END)
    graph.add_edge("writing", END)
    return graph.compile()
