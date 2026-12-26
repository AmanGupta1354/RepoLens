import { SourceLink, sameSource } from './Source.jsx'

// Each statement stands beside the code that supports it, like notes in the margin of a listing.
function Statement({ as: Tag = 'div', sources, open, onOpen, children }) {
  return (
    <Tag className="grid gap-x-8 gap-y-1 py-2 @2xl:grid-cols-[minmax(0,65ch)_minmax(12rem,18rem)]">
      <div className="max-w-prose">{children}</div>
      <div className="flex flex-wrap items-start gap-x-2 @2xl:flex-col">
        {sources.map((source, index) => (
          <SourceLink key={index} source={source} active={sameSource(source, open)} onOpen={onOpen} />
        ))}
      </div>
    </Tag>
  )
}

function Section({ title, children }) {
  return (
    <section className="mt-8 border-t border-line pt-5">
      <h2 className="mb-1 text-lg font-semibold">{title}</h2>
      {children}
    </section>
  )
}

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
  return (
    <div className="@container px-6 pt-5 pb-12">
      <p className="text-sm text-secondary-dark">
        Written by an AI model. Every statement links to a real place in the code, but it can still be wrong.
      </p>
      <section className="mt-3 text-[17px] leading-7">
        <h2 className="sr-only">What it does</h2>
        {summary.overview.map((item, index) => (
          <Statement key={index} sources={item.sources} {...shared}>
            {item.text}
          </Statement>
        ))}
      </section>

      {summary.reading_order.length > 0 && (
        <Section title="Where to start reading">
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
        <Section title="Main parts">
          {summary.modules.map((item, index) => (
            <Statement key={index} sources={item.sources} {...shared}>
              <h3 className="font-semibold">{item.name}</h3>
              <p>{item.text}</p>
            </Statement>
          ))}
        </Section>
      )}

      {summary.stack.length > 0 && (
        <Section title="Built with">
          {summary.stack.map((item, index) => (
            <Statement key={index} sources={item.sources} {...shared}>
              {item.text}
            </Statement>
          ))}
        </Section>
      )}

      <Section title="Set it up">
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
    </div>
  )
}
