import { count, wholeFile } from '../places.js'
import CodeText from './CodeText.jsx'
import Page, { Missing, Section } from './Page.jsx'
import { SourceLink } from './Source.jsx'
import Statement from './Statement.jsx'

// The model writes one chapter for each question that a newcomer has about the project.
const topicId = (topic) => `explain-${topic + 1}`
const partId = (topic, part) => `${topicId(topic)}-${part + 1}`

function Files({ topic, notes, open, onOpen }) {
  const { files: paths, sections } = topic
  const described = new Set(
    sections.flatMap((part) => part.paragraphs.flatMap((one) => one.sources.map((source) => source.path))),
  )
  return (
    <details>
      <summary className="link small">
        {`Based on ${count(paths.length, 'file')}`}
        {described.size < paths.length && `, ${described.size} of them described`}
      </summary>
      <ul className="noted-files">
        {paths.map((path) => (
          <li key={path}>
            <SourceLink source={wholeFile(path)} active={open?.path === path && !open.start} onOpen={onOpen} full />
            <p className="prose muted small">
              {!described.has(path) && 'Not described in the text. '}
              {notes.get(path)}
            </p>
          </li>
        ))}
      </ul>
    </details>
  )
}

export default function ExplanationTab({ explanation, files, stage, running, open, onOpen }) {
  if (!explanation) {
    if (running && stage?.status !== 'failed' && stage?.status !== 'done') {
      return <Missing waiting="The detailed explanation is being written, one chapter after another. That takes a few minutes." />
    }
    const title =
      stage?.status === 'done'
        ? 'There is no code to explain in this repository.'
        : 'The detailed explanation could not be written.'
    return <Missing title={title} detail={stage?.detail} />
  }

  const { topics, missing } = explanation
  const notes = new Map(files.map((file) => [file.path, file.note]))
  const links = { open, onOpen }
  const sections = topics.map((topic, t) => ({
    id: topicId(t),
    title: topic.name,
    parts: topic.sections.map((part, p) => ({ id: partId(t, p), title: part.heading })),
  }))
  return (
    <Page sections={sections}>
      <p className="prose muted small">
        How the project does what it does, written by an AI model from the code itself. Every paragraph links to the lines it
        describes, but it can still be wrong.
      </p>
      {missing.length > 0 && (
        <p role="status" className="prose notice">
          <strong>Not explained:</strong> {missing.join(', ')}. {stage?.detail}
        </p>
      )}
      {topics.map((topic, t) => (
        <Section key={t} id={topicId(t)} title={topic.name}>
          {topic.question && <p className="prose muted">{topic.question}</p>}
          {topic.in_short && (
            <div className="lead">
              <Statement sources={topic.in_short.sources} {...links}>
                <p>
                  <CodeText text={topic.in_short.text} />
                </p>
              </Statement>
            </div>
          )}
          <Files topic={topic} notes={notes} {...links} />
          {topic.sections.map((part, p) => (
            <section key={p} id={partId(t, p)} tabIndex={-1} className="subsection">
              <h3>{part.heading}</h3>
              {part.paragraphs.map((paragraph, index) => (
                <Statement key={index} sources={paragraph.sources} {...links}>
                  <p>
                    <CodeText text={paragraph.text} />
                  </p>
                </Statement>
              ))}
            </section>
          ))}
        </Section>
      ))}
    </Page>
  )
}
