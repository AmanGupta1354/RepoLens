import Page, { Section, TARGET } from './Page.jsx'
import { SourceLink } from './Source.jsx'
import Statement from './Statement.jsx'

export default function Overview({ summary, stage, running, open, onOpen }) {
  if (!summary) {
    return running ? (
      <p className="p-6 text-secondary-dark" role="status">
        Writing the overview. Free models can take a few minutes. The other tabs already work.
      </p>
    ) : (
      <div className="max-w-prose p-6">
        <p className="font-semibold">The overview could not be written.</p>
        <p className="mt-1 text-sm break-words text-secondary-dark">{stage?.detail}</p>
      </div>
    )
  }

  const shared = { open, onOpen }
  const moduleId = (index) => `overview-part-${index + 1}`
  const sections = [
    { id: 'overview-about', title: 'What it does' },
    summary.reading_order.length > 0 && { id: 'overview-start', title: 'Where to start reading' },
    summary.modules.length > 0 && {
      id: 'overview-parts',
      title: 'Main parts',
      parts: summary.modules.map((item, index) => ({ id: moduleId(index), title: item.name })),
    },
    summary.stack.length > 0 && { id: 'overview-stack', title: 'Built with' },
    { id: 'overview-setup', title: 'Set it up' },
  ].filter(Boolean)
  return (
    <Page sections={sections}>
      <p className="text-sm text-secondary-dark">
        Written by an AI model. Every statement links to a real place in the code, but it can still be wrong.
      </p>
      <section id="overview-about" tabIndex={-1} className={`mt-3 text-[17px] leading-7 ${TARGET}`}>
        <h2 className="sr-only">What it does</h2>
        {summary.overview.map((item, index) => (
          <Statement key={index} sources={item.sources} {...shared}>
            {item.text}
          </Statement>
        ))}
      </section>

      {summary.reading_order.length > 0 && (
        <Section id="overview-start" title="Where to start reading">
          <ol className="list-decimal pl-5 marker:text-secondary-dark">
            {summary.reading_order.map(({ path, reason }) => (
              <li key={path} className="py-1.5">
                <SourceLink source={{ path, start: null, end: null }} active={open?.path === path} onOpen={onOpen} full />
                <p className="max-w-prose">{reason}</p>
              </li>
            ))}
          </ol>
        </Section>
      )}

      {summary.modules.length > 0 && (
        <Section id="overview-parts" title="Main parts">
          {summary.modules.map((item, index) => (
            <Statement key={index} id={moduleId(index)} sources={item.sources} {...shared}>
              <h3 className="font-semibold">{item.name}</h3>
              <p>{item.text}</p>
            </Statement>
          ))}
        </Section>
      )}

      {summary.stack.length > 0 && (
        <Section id="overview-stack" title="Built with">
          {summary.stack.map((item, index) => (
            <Statement key={index} sources={item.sources} {...shared}>
              {item.text}
            </Statement>
          ))}
        </Section>
      )}

      <Section id="overview-setup" title="Set it up">
        {summary.setup.length > 0 ? (
          <ol className="list-decimal pl-5 marker:text-secondary-dark">
            {summary.setup.map((item, index) => (
              <li key={index}>
                <Statement sources={item.sources} {...shared}>
                  {item.text}
                </Statement>
              </li>
            ))}
          </ol>
        ) : (
          <p className="py-2 text-secondary-dark">The repository does not say how to install or run it.</p>
        )}
      </Section>
    </Page>
  )
}
