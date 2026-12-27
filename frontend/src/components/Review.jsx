import { SourceLink, sameSource } from './Source.jsx'

const SEVERITY = {
  high: ['High', 'text-danger'],
  medium: ['Medium', 'text-ink'],
  low: ['Low', 'text-secondary-dark'],
}
const KIND = { bug: 'Bug', security: 'Security', design: 'Design' }
const SCANNER = { done: 'text-ink', skipped: 'text-secondary-dark', failed: 'text-danger' }
const files = (count) => `${count} ${count === 1 ? 'file' : 'files'}`

function Quote({ finding }) {
  const lines = finding.quote.split('\n')
  // The spaces that all lines start with only push the code out of view.
  const indent = Math.min(...lines.filter((line) => line.trim()).map((line) => line.search(/\S/)))
  return (
    <pre tabIndex={0} aria-label="The code this is about" className="mt-2 overflow-x-auto border-l-2 border-line-dark py-1 pl-3 font-mono text-[13px] leading-5">
      {lines.map((line, index) => (
        <div key={index}>
          <span className="mr-4 inline-block min-w-6 text-right text-secondary-dark select-none">{finding.start + index}</span>
          {line.slice(indent)}
        </div>
      ))}
    </pre>
  )
}

function Finding({ finding, open, onOpen }) {
  const place = { path: finding.path, start: finding.start, end: finding.end }
  const [severity, colour] = SEVERITY[finding.severity]
  const [first, ...others] = finding.sources
  return (
    <li className="grid gap-x-6 gap-y-1 border-t border-line py-5 first:border-t-0 @2xl:grid-cols-[6rem_minmax(0,1fr)]">
      <p className="flex gap-x-3 text-sm @2xl:flex-col">
        <span className={`font-semibold ${colour}`}>{severity}</span>
        <span className="text-secondary-dark">{KIND[finding.kind]}</span>
      </p>
      <div className="min-w-0">
        <h3 className="max-w-prose font-semibold break-words">{finding.title}</h3>
        <SourceLink source={place} active={sameSource(place, open)} onOpen={onOpen} full />
        <Quote finding={finding} />
        <p className="mt-3 max-w-prose break-words">{finding.explanation}</p>
        {finding.suggestion && (
          <p className="mt-2 max-w-prose break-words">
            <span className="font-semibold">Possible fix: </span>
            {finding.suggestion}
          </p>
        )}
        <p className="mt-2 text-sm break-words text-secondary-dark">
          Reported by {first.by}
          {others.map((source, index) => (
            <span key={index}>
              {`, also by ${source.by}`}
              {source.title !== finding.title && ` ("${source.title}")`}
            </span>
          ))}
        </p>
      </div>
    </li>
  )
}

function Findings({ title, note, findings, open, onOpen }) {
  if (findings.length === 0) return null
  return (
    <section className="mt-8 border-t border-line pt-5">
      <h2 className="text-lg font-semibold">{`${title} (${findings.length})`}</h2>
      <p className="max-w-prose text-sm text-secondary-dark">{note}</p>
      <ul>
        {findings.map((finding) => (
          <Finding key={finding.id} finding={finding} open={open} onOpen={onOpen} />
        ))}
      </ul>
    </section>
  )
}

function FileNames({ title, paths, onOpen }) {
  if (paths.length === 0) return null
  return (
    <details>
      <summary className="flex min-h-11 w-fit cursor-pointer items-center font-semibold text-primary hover:underline">
        {`${title}: ${files(paths.length)}`}
      </summary>
      <ul className="pb-2 pl-5">
        {paths.map((path) => (
          <li key={path}>
            <SourceLink source={{ path, start: null, end: null }} onOpen={onOpen} full />
          </li>
        ))}
      </ul>
    </details>
  )
}

function Status({ stage, running }) {
  if (running && (stage?.status === 'waiting' || stage?.status === 'running')) {
    return (
      <p role="status" className="mt-3 max-w-prose">
        A model is still reading the main files. Until then, this list has only the reports of the scanners.
      </p>
    )
  }
  if (stage?.status !== 'failed' && stage?.status !== 'partial') return null
  return (
    <div role="status" className="mt-3 max-w-prose">
      <p className="font-semibold">
        {stage.status === 'failed' ? 'The model review did not finish, so this list has only the reports of the scanners.' : 'Some files could not be reviewed.'}
      </p>
      <p className="text-sm break-words text-secondary-dark">{stage.detail}</p>
    </div>
  )
}

export default function Review({ review, stage, running, open, onOpen }) {
  if (!review) {
    return running ? (
      <p className="p-6 text-secondary-dark" role="status">
        The review starts when the main files are described. The other tabs already work.
      </p>
    ) : (
      <div className="max-w-prose p-6">
        <p className="font-semibold">The code could not be reviewed.</p>
        <p className="mt-1 text-sm break-words text-secondary-dark">{stage?.detail}</p>
      </div>
    )
  }

  const likely = review.findings.filter((finding) => finding.label === 'LIKELY')
  const notes = review.findings.filter((finding) => finding.label === 'DESIGN NOTE')
  const read = review.reviewed.length + review.partly_reviewed.length
  const shared = { open, onOpen }
  return (
    <div className="@container px-6 pt-5 pb-12">
      <p className="max-w-prose text-sm text-secondary-dark">
        These findings come from reading the code, not from running it. Each one quotes the exact lines it is about, but nobody has
        checked yet that it is right, so read the code before you change anything.
      </p>
      <Status stage={stage} running={running} />
      {review.findings.length === 0 && stage?.status === 'done' && (
        <p className="mt-6 max-w-prose">
          <span className="font-semibold">No problems were reported</span> in the {files(read)} that the model read. That does not
          prove that there are none.
        </p>
      )}

      <Findings title="Likely problems" note="Not verified yet. The most serious ones come first." findings={likely} {...shared} />
      <Findings title="Design notes" note="These work today, but may cause trouble later." findings={notes} {...shared} />

      <section className="mt-8 border-t border-line pt-5">
        <h2 className="text-lg font-semibold">What was checked</h2>
        <ul className="mt-2 mb-3">
          {review.scanners.map((scanner) => (
            <li key={scanner.name} className="flex flex-wrap gap-x-3 py-1">
              <span className="w-20 font-semibold">{scanner.name}</span>
              <span className={`min-w-0 break-words ${SCANNER[scanner.status]}`}>
                {scanner.status === 'done' ? scanner.detail : `${scanner.status === 'failed' ? 'Failed' : 'Not run'}: ${scanner.detail}`}
              </span>
            </li>
          ))}
        </ul>
        <FileNames title="Read by the model" paths={review.reviewed} onOpen={onOpen} />
        <FileNames title="Only the beginning was read" paths={review.partly_reviewed} onOpen={onOpen} />
        <FileNames title="Not read by the model" paths={review.not_reviewed} onOpen={onOpen} />
        <p className="max-w-prose text-sm text-secondary-dark">Tests are not reviewed. RepoLens reads the most important files first.</p>
      </section>
    </div>
  )
}
