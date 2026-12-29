// The findings, most serious first. Nothing was executed, so every finding is labelled "Not tested".
import { CircleHelp, CircleSlash, ShieldCheck } from 'lucide-react'
import { bySeverity, count, lineOf, placeOf, samePlace, SEVERITY, shortPath, wholeFile } from '../places.js'
import CodeText from './CodeText.jsx'
import Page, { Missing, Section } from './Page.jsx'
import { SourceLink } from './Source.jsx'

const KIND = { bug: 'Bug', security: 'Security', design: 'Design' }
const VERDICT = {
  holds: [ShieldCheck, 'A second model could not disprove this'],
  unsure: [CircleHelp, 'A second model could not decide'],
  wrong: [CircleSlash, 'Why it was rejected'],
}

function CodeNow({ finding }) {
  const lines = finding.quote.split('\n')
  // The spaces that all lines start with only push the code out of view.
  const indent = Math.min(...lines.filter((line) => line.trim()).map((line) => line.search(/\S/)))
  return (
    <pre tabIndex={0} role="group" aria-label="The code this is about">
      {lines.map((line, index) => (
        <div key={index}>
          <span>{finding.start + index}</span>
          {line.slice(indent)}
        </div>
      ))}
    </pre>
  )
}

// What the second model said. It worked this out by reading, so nothing here is called a proof.
function SecondOpinion({ finding, open, onOpen }) {
  const { check } = finding
  if (!check) return null
  if (check.verdict === 'not checked') return <p className="prose muted small">Not checked by a second model: {check.reason}.</p>

  const [Icon, title] = VERDICT[check.verdict]
  const elsewhere = check.evidence.filter(({ path, line }) => path !== finding.path || line < finding.start || line > finding.end)
  const examples = [
    ['Should go wrong', check.trigger],
    ['Should work', check.control],
  ].filter(([, text]) => text)
  return (
    <div className={`opinion opinion-${check.verdict}`}>
      <Icon aria-hidden="true" size={18} />
      <div className="prose">
        <h4>{title}</h4>
        <p>
          <CodeText text={check.reason} />
        </p>
        {finding.label !== 'REJECTED' && examples.length > 0 && (
          <dl>
            {examples.map(([name, text]) => (
              <div key={name}>
                <dt>{name}: </dt>
                <dd>{text}</dd>
              </div>
            ))}
          </dl>
        )}
        {elsewhere.length > 0 && (
          <p>
            <span className="muted">Also decided by </span>
            {elsewhere.map(({ path, line }) => (
              <SourceLink
                key={`${path}:${line}`}
                source={lineOf(path, line)}
                active={samePlace(lineOf(path, line), open)}
                onOpen={onOpen}
              />
            ))}
          </p>
        )}
        <p className="muted small">Worked out by reading, not by running the code. Checked by {check.model}.</p>
      </div>
    </div>
  )
}

const findingId = (finding) => `finding-${finding.id}`

function FindingItem({ finding, open, onOpen }) {
  const [first, ...others] = finding.sources
  const rejected = finding.label === 'REJECTED'
  const suggestion = rejected || /^n\/?a\.?$/i.test(finding.suggestion.trim()) ? '' : finding.suggestion
  return (
    <li id={findingId(finding)} tabIndex={-1} className={`finding finding-${finding.severity}`}>
      <p className="finding-meta">
        <span className="finding-severity">{SEVERITY[finding.severity]}</span>
        <span className="muted">{KIND[finding.kind]}</span>
        <span className="untested">Not tested</span>
      </p>
      <h3>{finding.title}</h3>
      <SourceLink source={placeOf(finding)} active={samePlace(placeOf(finding), open)} onOpen={onOpen} full />
      <p className="prose">
        <CodeText text={finding.explanation} />
      </p>
      <div className={suggestion ? 'change change-both' : 'change'}>
        <div>
          <h4>Code now</h4>
          <CodeNow finding={finding} />
        </div>
        {suggestion && (
          <div className="change-after">
            <h4>Suggested change</h4>
            <p>
              <CodeText text={suggestion} />
            </p>
          </div>
        )}
      </div>
      <SecondOpinion finding={finding} open={open} onOpen={onOpen} />
      <p className="muted small breakable">
        Reported by {first.by}
        {others.map((source, index) => (
          <span key={index}>
            {`, also by ${source.by}`}
            {source.title !== finding.title && ` ("${source.title}")`}
          </span>
        ))}
      </p>
    </li>
  )
}

function FileNames({ title, paths, onOpen }) {
  if (paths.length === 0) return null
  return (
    <details>
      <summary className="link">{`${title}: ${count(paths.length, 'file')}`}</summary>
      <ul className="noted-files">
        {paths.map((path) => (
          <li key={path}>
            <SourceLink source={wholeFile(path)} active={false} onOpen={onOpen} full />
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
      <p role="status" className="prose notice">
        {isPending(stage)
          ? 'A model is still reading the main files. Until then, this list has only the reports of the scanners.'
          : 'A second model is now trying to disprove each finding. Many first reports are wrong, so this list will get shorter.'}
      </p>
    )
  }
  const problems = [
    [
      stage,
      stage?.status === 'failed'
        ? 'The model review did not finish, so this list has only the reports of the scanners.'
        : 'Some files could not be reviewed.',
    ],
    [
      checkStage,
      checkStage?.status === 'failed'
        ? 'No second model could check the findings.'
        : 'Some findings could not be checked by a second model.',
    ],
  ]
  const shown = problems.filter(([one]) => isIncomplete(one))
  if (shown.length === 0) return null
  return (
    <div role="status" className="prose notice">
      {shown.map(([one, text]) => (
        <div key={text}>
          <p>{text}</p>
          <p className="muted small breakable">{one.detail}</p>
        </div>
      ))}
    </div>
  )
}

// With `file`, only the findings of that file are shown.
export default function ReviewTab({ review, stage, checkStage, running, file, onShowAll, open, onOpen }) {
  if (!review) {
    return running ? (
      <Missing waiting="The review starts when the main files are described. The other tabs already work." />
    ) : (
      <Missing title="The code could not be reviewed." detail={stage?.detail} />
    )
  }

  const shown = bySeverity(review.findings.filter((finding) => !file || finding.path === file))
  const labelled = (label) => shown.filter((finding) => finding.label === label)
  const rejected = labelled('REJECTED')
  const read = review.reviewed.length + review.partly_reviewed.length
  const links = { open, onOpen }
  const groups = [
    {
      id: 'review-likely',
      title: 'Likely problems',
      findings: labelled('LIKELY').filter((finding) => finding.verified),
      note: 'A second model tried to disprove these and could not. Both can still be wrong.',
    },
    {
      id: 'review-unverified',
      title: 'Not verified',
      findings: labelled('LIKELY').filter((finding) => !finding.verified),
      note: 'Reported once, and not supported by a second model.',
    },
    {
      id: 'review-notes',
      title: 'Design notes',
      findings: labelled('DESIGN NOTE'),
      note: 'These work today, but may cause trouble later.',
    },
  ].filter((group) => group.findings.length > 0)
  const sections = groups.map(({ id, title, findings }) => ({
    id,
    title: `${title} (${findings.length})`,
    parts: findings.map((finding) => ({ id: findingId(finding), title: finding.title })),
  }))
  if (rejected.length) sections.push({ id: 'review-rejected', title: `Rejected (${rejected.length})` })
  sections.push({ id: 'review-checked', title: 'What was checked' })

  return (
    <Page key={file} sections={sections}>
      {file && (
        <div role="status" className="filter">
          <p className="breakable">
            Only findings in <code title={file}>{shortPath(file)}</code>
          </p>
          <button type="button" className="link small" onClick={onShowAll}>
            Show all findings
          </button>
        </div>
      )}
      <p className="prose muted small">
        These findings come from reading the code, not from running it, so each one is labelled{' '}
        <span className="untested">Not tested</span>. They quote the exact lines, but models make mistakes: read the code before
        you change anything.
      </p>
      <Status stage={stage} checkStage={checkStage} running={running} />
      {review.findings.length === 0 && stage?.status === 'done' && (
        <p className="prose">
          <strong>No problems were reported</strong> in the {count(read, 'file')} that the model read. That does not prove that
          there are none.
        </p>
      )}
      {rejected.length > 0 && rejected.length === review.findings.length && (
        <p className="prose">
          <strong>No problem is left.</strong> The second model rejected everything that was reported. That does not prove that
          there are no problems.
        </p>
      )}

      {groups.map(({ id, title, note, findings }) => (
        <Section key={id} id={id} title={`${title} (${findings.length})`}>
          <p className="prose muted small">{note}</p>
          <ul>
            {findings.map((finding) => (
              <FindingItem key={finding.id} finding={finding} {...links} />
            ))}
          </ul>
        </Section>
      ))}

      {/* Closed at first, because most of these are mistakes. They stay readable, because the second model can be wrong too. */}
      {rejected.length > 0 && (
        <Section id="review-rejected" title={`Rejected (${rejected.length})`}>
          <p className="prose muted small">
            The first model or a scanner reported these, and a second model says that they are wrong.
          </p>
          <details>
            <summary className="link">Show them with the reasons</summary>
            <ul>
              {rejected.map((finding) => (
                <FindingItem key={finding.id} finding={finding} {...links} />
              ))}
            </ul>
          </details>
        </Section>
      )}

      <Section id="review-checked" title="What was checked">
        <ul className="scanners">
          {review.scanners.map((scanner) => (
            <li key={scanner.name}>
              <strong>{scanner.name}</strong>
              <span className={`breakable scanner-${scanner.status}`}>
                {scanner.status === 'done'
                  ? scanner.detail
                  : `${scanner.status === 'failed' ? 'Failed' : 'Not run'}: ${scanner.detail}`}
              </span>
            </li>
          ))}
        </ul>
        <FileNames title="Read by the model" paths={review.reviewed} onOpen={onOpen} />
        <FileNames title="Only the beginning was read" paths={review.partly_reviewed} onOpen={onOpen} />
        <FileNames title="Not read by the model" paths={review.not_reviewed} onOpen={onOpen} />
        <p className="prose muted small">Tests are not reviewed. RepoLens reads the most important files first.</p>
      </Section>
    </Page>
  )
}
