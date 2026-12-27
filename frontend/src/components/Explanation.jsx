import CodeText from './CodeText.jsx'
import Page, { Section, TARGET } from './Page.jsx'
import { SourceLink } from './Source.jsx'
import Statement from './Statement.jsx'

const topicId = (topic) => `explain-${topic + 1}`
const partId = (topic, part) => `${topicId(topic)}-${part + 1}`

function Files({ topic, notes, open, onOpen }) {
  const { files: paths, sections } = topic
  const described = new Set(sections.flatMap((part) => part.paragraphs.flatMap((one) => one.sources.map((source) => source.path))))
  return (
    <details>
      <summary className="flex min-h-11 w-fit cursor-pointer items-center text-sm font-semibold text-primary hover:underline">
        {`Based on ${paths.length === 1 ? '1 file' : `${paths.length} files`}`}
        {described.size < paths.length && `, ${described.size} of them described`}
      </summary>
      <ul className="pb-3">
        {paths.map((path) => (
          <li key={path} className="py-1">
            <SourceLink source={{ path, start: null, end: null }} active={open?.path === path && !open.start} onOpen={onOpen} full />
            <p className="max-w-prose px-1 text-sm break-words text-secondary-dark">
              {!described.has(path) && 'Not described in the text. '}
              {notes[path]}
            </p>
          </li>
        ))}
      </ul>
    </details>
  )
}

export default function Explanation({ explanation, files, stage, running, open, onOpen }) {
  if (!explanation) {
    return running && stage?.status !== 'failed' && stage?.status !== 'done' ? (
      <p className="p-6 text-secondary-dark" role="status">
        The detailed explanation is written after the overview and the diagram. The other tabs already work.
      </p>
    ) : (
      <div className="max-w-prose p-6">
        <p className="font-semibold">
          {stage?.status === 'done' ? 'There is no code to explain in this repository.' : 'The detailed explanation could not be written.'}
        </p>
        <p className="mt-1 text-sm break-words text-secondary-dark">{stage?.detail}</p>
      </div>
    )
  }

  const { topics, missing } = explanation
  const notes = Object.fromEntries(files.map((file) => [file.path, file.note]))
  const sections = topics.map((topic, t) => ({
    id: topicId(t),
    title: topic.name,
    parts: topic.sections.map((part, p) => ({ id: partId(t, p), title: part.heading })),
  }))
  return (
    <Page sections={sections}>
      <p className="max-w-prose text-sm text-secondary-dark">
        How each part of the system works, written by an AI model from the code itself. Every paragraph links to the lines it
        describes, but it can still be wrong.
      </p>
      {missing.length > 0 && (
        <p role="status" className="mt-3 max-w-prose">
          <span className="font-semibold">Not explained:</span> {missing.join(', ')}. {stage?.detail}
        </p>
      )}
      {topics.map((topic, t) => (
        <Section key={t} id={topicId(t)} title={topic.name}>
          <Files topic={topic} notes={notes} open={open} onOpen={onOpen} />
          {topic.sections.map((part, p) => (
            <section key={p} id={partId(t, p)} tabIndex={-1} className={`mt-4 ${TARGET}`}>
              <h3 className="font-semibold break-words">{part.heading}</h3>
              {part.paragraphs.map((paragraph, index) => (
                <Statement key={index} sources={paragraph.sources} open={open} onOpen={onOpen}>
                  <p className="break-words">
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
