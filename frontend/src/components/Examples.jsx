import { useState } from 'react'
import { EXAMPLES, linkTo } from '../examples.js'
import CodeText from './CodeText.jsx'

// Shows what RepoLens does with real results: choose a statement and see the lines behind it, as on the results page.
export default function Examples() {
  const [chosen, setChosen] = useState(0)
  const example = EXAMPLES[chosen]
  const fileName = example.path.split('/').at(-1)
  return (
    <div className="grid gap-x-12 gap-y-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <ul className="self-start divide-y divide-line border-y border-line">
        {EXAMPLES.map((one, index) => (
          <li key={one.title}>
            <button
              type="button"
              onClick={() => setChosen(index)}
              aria-expanded={index === chosen}
              aria-controls={`example-${index}`}
              className={`min-h-11 w-full py-3 text-left font-semibold ${index === chosen ? 'text-ink' : 'text-primary hover:underline'}`}
            >
              {one.title}
            </button>
            <p id={`example-${index}`} hidden={index !== chosen} className="max-w-prose pb-4 break-words">
              <CodeText text={one.text} />
            </p>
          </li>
        ))}
      </ul>
      <figure aria-live="polite" className="min-w-0 self-start border border-line-dark bg-white">
        <figcaption className="flex flex-wrap items-center justify-between gap-x-4 border-b border-line px-4 text-sm">
          <span className="py-2.5 font-mono text-xs break-all">{example.path}</span>
          <a href={linkTo(example)} className="inline-flex min-h-11 items-center font-semibold text-primary underline decoration-line-dark underline-offset-4 hover:decoration-primary">
            See it on GitHub
          </a>
        </figcaption>
        <pre tabIndex={0} role="group" aria-label={`Lines of ${fileName}`} className="overflow-x-auto py-3 font-mono text-[13px] leading-6">
          <code key={chosen} className="block w-max min-w-full">
            {example.code.map((line, index) => {
              const number = example.firstLine + index
              const marked = number >= example.start && number <= example.end
              return (
                <span key={number} className={`block pr-4 ${marked ? 'marked' : ''}`}>
                  <span className="mr-4 inline-block w-11 text-right text-secondary-dark select-none">{number}</span>
                  {line}
                  {'\n'}
                </span>
              )
            })}
          </code>
        </pre>
      </figure>
    </div>
  )
}
