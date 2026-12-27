import Page, { Section } from './Page.jsx'
import { SourceLink, sameSource } from './Source.jsx'

const SEVERITY = {
  high: ['High', 'text-danger'],
  medium: ['Medium', 'text-ink'],
  low: ['Low', 'text-secondary-dark'],
}
const VERDICT = {
  holds: 'A second model could not disprove this',
  unsure: 'A second model could not decide',
  wrong: 'Why it was rejected',
}
const KIND = { bug: 'Bug', security: 'Security', design: 'Design' }
const SCANNER = { done: 'text-ink', skipped: 'text-secondary-dark', failed: 'text-danger' }
const files = (count) => `${count} ${count === 1 ? 'file' : 'files'}`

function Quote({ finding }) {
  const lines = finding.quote.split('\n')
  // The spaces that all lines start with only push the code out of view.
  const indent = Math.min(...lines.filter((line) => line.trim()).map((line) => line.search(/\S/)))
  return (
    <pre tabIndex={0} role="group" aria-label="The code this is about" className="mt-2 overflow-x-auto border-l-2 border-line-dark py-1 pl-3 font-mono text-[13px] leading-5">
      {lines.map((line, index) => (
        <div key={index}>
          <span className="mr-4 inline-block min-w-6 text-right text-secondary-dark select-none">{finding.start + index}</span>
          {line.slice(indent)}
        </div>
      ))}
    </pre>
  )
}

// What the second model said. It worked this out by reading, so nothing here is called a proof.
function SecondCheck({ finding, open, onOpen }) {
  const { check } = finding
  if (!check) return null
  if (check.verdict === 'not checked') {
    return <p className="mt-2 max-w-prose text-sm break-words text-secondary-dark">Not checked by a second model: {check.reason}.</p>
  }
  const elsewhere = check.evidence.filter(({ path, line }) => path !== finding.path || line < finding.start || line > finding.end)
  const examples = [
    ['Should go wrong', check.trigger],
    ['Should work', check.control],
  ].filter(([, text]) => text)
  return (
    <div className="mt-3 max-w-prose border-l-2 border-line pl-3">
      <h4 className="font-semibold">{VERDICT[check.verdict]}</h4>
      <p className="break-words">{check.reason}</p>
      {finding.label !== 'REJECTED' && (
        <dl className="mt-1">
          {examples.map(([name, text]) => (
            <div key={name}>
              <dt className="inline text-secondary-dark">{name}: </dt>
              <dd className="inline break-words">{text}</dd>
            </div>
          ))}
        </dl>
      )}
      {elsewhere.length > 0 && (
        <p>
          <span className="text-secondary-dark">Also decided by </span>
          {elsewhere.map(({ path, line }) => {
            const place = { path, start: line, end: line }
            return <SourceLink key={`${path}:${line}`} source={place} active={sameSource(place, open)} onOpen={onOpen} />
          })}
        </p>
      )}
      <p className="text-sm text-secondary-dark">Worked out by reading, not by running the code. Checked by {check.model}.</p>
    </div>
  )
}

const findingId = (finding) => `finding-${finding.id}`

function Finding({ finding, open, onOpen }) {
  const place = { path: finding.path, start: finding.start, end: finding.end }
  const [severity, colour] = SEVERITY[finding.severity]
  const [first, ...others] = finding.sources
  return (
    <li id={findingId(finding)} tabIndex={-1} className="grid scroll-mt-14 gap-x-6 gap-y-1 border-t border-line py-5 first:border-t-0 focus:outline-none @2xl:grid-cols-[6rem_minmax(0,1fr)]">
      <p className="flex gap-x-3 text-sm @2xl:flex-col">
        <span className={`font-semibold ${colour}`}>{severity}</span>
        <span className="text-secondary-dark">{KIND[finding.kind]}</span>
      </p>
      <div className="min-w-0">
        <h3 className="max-w-prose font-semibold break-words">{finding.title}</h3>
        <SourceLink source={place} active={sameSource(place, open)} onOpen={onOpen} full />
        <Quote finding={finding} />
        <p className="mt-3 max-w-prose break-words">{finding.explanation}</p>
        {finding.suggestion && finding.label !== 'REJECTED' && (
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
        <SecondCheck finding={finding} open={open} onOpen={onOpen} />
      </div>
    </li>
  )
}

function Findings({ id, title, note, findings, open, onOpen }) {
  if (findings.length === 0) return null
  return (
    <Section id={id} title={`${title} (${findings.length})`}>
      <p className="max-w-prose text-sm text-secondary-dark">{note}</p>
      <ul>
        {findings.map((finding) => (
          <Finding key={finding.id} finding={finding} open={open} onOpen={onOpen} />
        ))}
      </ul>
    </Section>
  )
}

// Closed at first, because most of these are mistakes. They stay readable, because the second model can be wrong too.
function Rejected({ findings, ...shared }) {
  if (findings.length === 0) return null
  return (
    <Section id="review-rejected" title={`Rejected (${findings.length})`}>
      <p className="max-w-prose text-sm text-secondary-dark">The first model or a scanner reported these, and a second model says that they are wrong.</p>
      <details>
        <summary className="flex min-h-11 w-fit cursor-pointer items-center font-semibold text-primary hover:underline">Show them with the reasons</summary>
        <ul>
          {findings.map((finding) => (
            <Finding key={finding.id} finding={finding} {...shared} />
          ))}
        </ul>
      </details>
    </Section>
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

const isPending = (stage) => stage?.status === 'waiting' || stage?.status === 'running'
const isIncomplete = (stage) => stage?.status === 'failed' || stage?.status === 'partial'

function Status({ stage, checkStage, running }) {
  if (running && (isPending(stage) || isPending(checkStage))) {
    return (
      <p role="status" className="mt-3 max-w-prose">
        {isPending(stage)
          ? 'A model is still reading the main files. Until then, this list has only the reports of the scanners.'
          : 'A second model is now trying to disprove each finding. Many first reports are wrong, so this list will get shorter.'}
      </p>
    )
  }
  const problems = [
    [stage, stage?.status === 'failed' ? 'The model review did not finish, so this list has only the reports of the scanners.' : 'Some files could not be reviewed.'],
    [checkStage, checkStage?.status === 'failed' ? 'No second model could check the findings.' : 'Some findings could not be checked by a second model.'],
  ].filter(([one]) => isIncomplete(one))
  if (problems.length === 0) return null
  return (
    <div role="status" className="mt-3 max-w-prose">
      {problems.map(([one, text]) => (
        <div key={one.name}>
          <p className="font-semibold">{text}</p>
          <p className="text-sm break-words text-secondary-dark">{one.detail}</p>
        </div>
      ))}
    </div>
  )
}

export default function Review({ review, stage, checkStage, running, open, onOpen }) {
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

  const labelled = (label) => review.findings.filter((finding) => finding.label === label)
  const likely = labelled('LIKELY').filter((finding) => finding.verified)
  const unverified = labelled('LIKELY').filter((finding) => !finding.verified)
  const notes = labelled('DESIGN NOTE')
  const rejected = labelled('REJECTED')
  const read = review.reviewed.length + review.partly_reviewed.length
  const shared = { open, onOpen }
  const groups = [
    ['review-likely', 'Likely problems', likely, 'A second model tried to disprove these and could not. Both can still be wrong. The most serious ones come first.'],
    ['review-unverified', 'Not verified', unverified, 'Reported once, and not confirmed by a second model.'],
    ['review-notes', 'Design notes', notes, 'These work today, but may cause trouble later.'],
  ]
  const sections = [
    ...groups
      .filter(([, , findings]) => findings.length > 0)
      .map(([id, title, findings]) => ({
        id,
        title: `${title} (${findings.length})`,
        parts: findings.map((finding) => ({ id: findingId(finding), title: finding.title })),
      })),
    rejected.length > 0 && { id: 'review-rejected', title: `Rejected (${rejected.length})` },
    { id: 'review-checked', title: 'What was checked' },
  ].filter(Boolean)
  return (
    <Page sections={sections}>
      <p className="max-w-prose text-sm text-secondary-dark">
        These findings come from reading the code, not from running it. Each one quotes the exact lines it is about, but models make
        mistakes, so read the code before you change anything.
      </p>
      <Status stage={stage} checkStage={checkStage} running={running} />
      {review.findings.length === 0 && stage?.status === 'done' && (
        <p className="mt-6 max-w-prose">
          <span className="font-semibold">No problems were reported</span> in the {files(read)} that the model read. That does not
          prove that there are none.
        </p>
      )}

      {rejected.length > 0 && rejected.length === review.findings.length && (
        <p className="mt-6 max-w-prose">
          <span className="font-semibold">No problem is left.</span> The second model rejected everything that was reported. That does
          not prove that there are no problems.
        </p>
      )}

      {groups.map(([id, title, findings, note]) => (
        <Findings key={id} id={id} title={title} note={note} findings={findings} {...shared} />
      ))}
      <Rejected findings={rejected} {...shared} />

      <Section id="review-checked" title="What was checked">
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
      </Section>
    </Page>
  )
}
