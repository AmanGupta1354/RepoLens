// Three real results of RepoLens reading its own code, for the start page. The names and the quoted sentences come from
// the analysis, and the lines from the files at this commit, so do not change them by hand.
const COMMIT = '0038e4b43db7cca50a0cb007b1bddf4034ec1dd5'

export const linkTo = ({ path, start, end }) =>
  `https://github.com/AmanGupta1354/RepoLens/blob/${COMMIT}/${path}#L${start}${end === start ? '' : `-L${end}`}`

export const EXAMPLES = [
  {
    title: "It explains the code",
    text: "`get_file` asks `db.file` for a stored file by analysis id and repository path. No path on the local computer is ever opened, so the endpoint can only return content that was already ingested into the database.",
    path: "backend/repolens/api/analyses.py",
    start: 116,
    end: 123,
    firstLine: 116,
    code: [
      "@router.get(\"/{analysis_id}/files/{path:path}\")",
      "def get_file(analysis_id: str, path: str, request: Request) -> dict:",
      "    \"\"\"Read a file from the database. No path on this computer is ever opened.\"\"\"",
      "    db: Database = request.app.state.db",
      "    file = db.file(analysis_id, path)",
      "    if file is None:",
      "        raise HTTPException(404, \"This file is not part of the analysis.\")",
      "    return file",
    ],
  },
  {
    title: "It shows how files are connected",
    text: "\"Frontend API client\" uses \"Analysis API endpoints\": on this line, the page requests `POST /api/analyses` from the backend.",
    path: "frontend/src/api.js",
    start: 19,
    end: 19,
    firstLine: 18,
    code: [
      "export const startAnalysis = (url) =>",
      "  request('/api/analyses', {",
      "    method: 'POST',",
      "    headers: { 'Content-Type': 'application/json' },",
      "    body: JSON.stringify({ url }),",
      "  })",
      "",
      "export const getAnalysis = (id) => request(`/api/analyses/${encodeURIComponent(id)}`)",
    ],
  },
  {
    title: "It throws out false alarms",
    text: "Semgrep reported that a value is inserted as HTML. The second model rejected this: \"The code inserts picture.svg as HTML via dangerouslySetInnerHTML, but it is explicitly sanitized using DOMPurify beforehand to prevent unsafe HTML injection.\"",
    path: "frontend/src/components/Diagram.jsx",
    start: 22,
    end: 22,
    firstLine: 17,
    code: [
      "export async function draw(text) {",
      "  const { default: mermaid } = await import('mermaid') // large, so it is downloaded only when needed",
      "  mermaid.initialize(MERMAID)",
      "  await document.fonts?.ready // Mermaid measures the text to size the boxes",
      "  const { svg, width } = await mermaid.render('architecture-diagram', text)",
      "  return { svg: DOMPurify.sanitize(svg, ONLY_SHAPES), width }",
      "}",
      "",
    ],
  },
]
