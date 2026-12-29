import { wholeFile } from '../places.js'
import CodeText from './CodeText.jsx'
import Page, { Missing, Section } from './Page.jsx'
import { SourceLink } from './Source.jsx'
import Statement from './Statement.jsx'

export default function SummaryTab({ summary, stage, running, open, onOpen }) {
  if (!summary) {
    return running ? (
      <Missing waiting="The summary is being written. Free models can take a few minutes. The file tree already works." />
    ) : (
      <Missing title="The summary could not be written." detail={stage?.detail} />
    )
  }

  const links = { open, onOpen }
  const moduleId = (index) => `summary-part-${index + 1}`
  const sections = [{ id: 'summary-about', title: 'What it does' }]
  if (summary.reading_order.length) sections.push({ id: 'summary-start', title: 'Where to start reading' })
  if (summary.modules.length) {
    sections.push({
      id: 'summary-parts',
      title: 'Main parts',
      parts: summary.modules.map((item, index) => ({ id: moduleId(index), title: item.name })),
    })
  }
  if (summary.stack.length) sections.push({ id: 'summary-stack', title: 'Built with' })
  sections.push({ id: 'summary-setup', title: 'Set it up' })

  return (
    <Page sections={sections}>
      <section id="summary-about" tabIndex={-1} className="section lead">
        <h2>What it does</h2>
        {summary.overview.map((item, index) => (
          <Statement key={index} sources={item.sources} {...links}>
            <CodeText text={item.text} />
          </Statement>
        ))}
        <p className="muted small">
          Written by an AI model. Every statement links to a real place in the code, but it can still be wrong.
        </p>
      </section>

      {summary.reading_order.length > 0 && (
        <Section id="summary-start" title="Where to start reading">
          <ol className="numbered">
            {summary.reading_order.map(({ path, reason }) => (
              <li key={path}>
                <SourceLink source={wholeFile(path)} active={open?.path === path} onOpen={onOpen} full />
                <p className="prose">
                  <CodeText text={reason} />
                </p>
              </li>
            ))}
          </ol>
        </Section>
      )}

      {summary.modules.length > 0 && (
        <Section id="summary-parts" title="Main parts">
          {summary.modules.map((item, index) => (
            <Statement key={index} id={moduleId(index)} sources={item.sources} {...links}>
              <h3>{item.name}</h3>
              <p>
                <CodeText text={item.text} />
              </p>
            </Statement>
          ))}
        </Section>
      )}

      {summary.stack.length > 0 && (
        <Section id="summary-stack" title="Built with">
          {summary.stack.map((item, index) => (
            <Statement key={index} sources={item.sources} {...links}>
              <CodeText text={item.text} />
            </Statement>
          ))}
        </Section>
      )}

      <Section id="summary-setup" title="Set it up">
        {summary.setup.length > 0 ? (
          <ol className="numbered">
            {summary.setup.map((item, index) => (
              <li key={index}>
                <Statement sources={item.sources} {...links}>
                  <CodeText text={item.text} />
                </Statement>
              </li>
            ))}
          </ol>
        ) : (
          <p className="muted">The repository does not say how to install or run it.</p>
        )}
      </Section>
    </Page>
  )
}
