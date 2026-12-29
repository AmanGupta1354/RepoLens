// The opening page of a report: first what the project is, why it exists and how it works, then how it is built.
import { wholeFile } from '../places.js'
import CodeText from './CodeText.jsx'
import Page, { Missing, Section } from './Page.jsx'
import { SourceLink } from './Source.jsx'
import Statement from './Statement.jsx'

const NOT_STATED = 'The repository does not name this problem itself. The AI model concluded it from what the project offers.'

// The parts with names. Older analyses have only "modules".
const NAMED = [
  { key: 'features', title: 'What you can do with it' },
  { key: 'flow', title: 'How it works', ordered: true },
  { key: 'ideas', title: 'The ideas behind it' },
  { key: 'modules', title: 'Main parts' },
]
const idOf = (key, index) => `summary-${key}${index === undefined ? '' : `-${index + 1}`}`

function Statements({ items, links }) {
  return items.map((item, index) => (
    <Statement key={index} sources={item.sources} {...links}>
      <p>
        <CodeText text={item.text} />
      </p>
    </Statement>
  ))
}

function NamedItems({ part, items, links }) {
  const list = items.map((item, index) => (
    <Statement key={index} id={idOf(part.key, index)} sources={item.sources} {...links}>
      <h3>{item.name}</h3>
      <p>
        <CodeText text={item.text} />
      </p>
    </Statement>
  ))
  if (!part.ordered) return list
  return (
    <ol className="numbered">
      {list.map((statement) => (
        <li key={statement.key}>{statement}</li>
      ))}
    </ol>
  )
}

export default function SummaryTab({ summary, stage, running, open, onOpen }) {
  if (!summary) {
    return running && stage?.status !== 'failed' ? (
      <Missing waiting="The summary is written last, from the finished explanation. That takes a few minutes." />
    ) : (
      <Missing title="The summary could not be written." detail={stage?.detail} />
    )
  }

  const links = { open, onOpen }
  const { problem = [], limits = [], stack, setup, reading_order: order } = summary
  const named = (key) => {
    const part = NAMED.find((one) => one.key === key)
    const items = summary[key] ?? []
    if (items.length === 0) return []
    const parts = items.map((item, index) => ({ id: idOf(key, index), title: item.name }))
    return [{ id: idOf(key), title: part.title, parts, content: <NamedItems part={part} items={items} links={links} /> }]
  }
  const simple = (key, title, items, note) =>
    items.length === 0
      ? []
      : [
          {
            id: idOf(key),
            title,
            content: (
              <>
                <Statements items={items} links={links} />
                {note && <p className="prose muted small">{note}</p>}
              </>
            ),
          },
        ]

  const sections = [
    ...simple('problem', 'The problem it solves', problem, !summary.problem_is_stated && NOT_STATED),
    ...named('features'),
    ...named('flow'),
    ...named('ideas'),
    ...simple('limits', 'Good to know', limits),
    ...named('modules'),
    ...simple('stack', 'Built with', stack),
    {
      id: idOf('setup'),
      title: 'Set it up',
      content: setup.length ? (
        <ol className="numbered">
          {setup.map((item, index) => (
            <li key={index}>
              <Statements items={[item]} links={links} />
            </li>
          ))}
        </ol>
      ) : (
        <p className="muted">The repository does not say how to install or run it.</p>
      ),
    },
  ]
  if (order.length > 0) {
    sections.push({
      id: idOf('start'),
      title: 'Where to start reading',
      content: (
        <ol className="numbered">
          {order.map(({ path, reason }) => (
            <li key={path}>
              <SourceLink source={wholeFile(path)} active={open?.path === path} onOpen={onOpen} full />
              <p className="prose">
                <CodeText text={reason} />
              </p>
            </li>
          ))}
        </ol>
      ),
    })
  }

  return (
    <Page sections={[{ id: idOf('about'), title: 'What it does' }, ...sections]}>
      <section id={idOf('about')} tabIndex={-1} className="section lead">
        <h2>What it does</h2>
        <Statements items={summary.overview} links={links} />
        <p className="muted small">
          Written by an AI model. Every statement links to a real place in the code, but it can still be wrong.
        </p>
      </section>
      {sections.map(({ id, title, content }) => (
        <Section key={id} id={id} title={title}>
          {content}
        </Section>
      ))}
    </Page>
  )
}
