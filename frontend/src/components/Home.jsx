import Examples from './Examples.jsx'
import LineGraph from './LineGraph.jsx'
import Logo from './Logo.jsx'
import Readiness from './Readiness.jsx'
import UrlForm from './UrlForm.jsx'

const SOURCE = 'https://github.com/AmanGupta1354/RepoLens'
const STEPS = [
  ['Read', 'It downloads one commit, hides any keys and passwords, and works out which files use which. It never runs the code.'],
  ['Explain', 'AI models describe the main files, draw the architecture and explain each part in detail.'],
  ['Review', 'Scanners and a model look for problems. A second model then tries to disprove each one.'],
  ['Check', 'Every quoted line is compared with the file. A statement without a real source is dropped.'],
]
const wide = 'mx-auto w-full max-w-7xl px-6'

export default function Home({ onSubmit, busy, error }) {
  return (
    <>
      <section className="relative overflow-hidden">
        <LineGraph className="absolute top-0 right-0 hidden h-full w-[44%] lg:block" />
        <div className={`relative py-14 sm:py-20 ${wide}`}>
          <h1 className="max-w-2xl text-4xl leading-[1.1] font-semibold tracking-tight text-balance sm:text-5xl">
            Find your way around an unfamiliar codebase
          </h1>
          <p className="mt-5 mb-9 max-w-xl text-lg">
            RepoLens reads a public repository and explains how it works, how its parts are connected and what may be wrong.
            Every statement links to the lines it is based on.
          </p>
          <div className="max-w-2xl">
            <UrlForm onSubmit={onSubmit} busy={busy} error={error} />
            <Readiness />
          </div>
        </div>
      </section>

      <section aria-labelledby="examples" className="border-t border-line">
        <div className={`py-12 sm:py-16 ${wide}`}>
          <h2 id="examples" className="text-2xl font-semibold">RepoLens, read by RepoLens</h2>
          <p className="mt-2 mb-8 max-w-prose text-secondary-dark">Three real results from its own code. Choose one to see the lines behind it.</p>
          <Examples />
        </div>
      </section>

      <section aria-labelledby="how" className="border-t border-line">
        <div className={`py-12 sm:py-16 ${wide}`}>
          <h2 id="how" className="text-2xl font-semibold">How it works</h2>
          <ol className="mt-8 grid gap-x-10 gap-y-8 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map(([title, text], index) => (
              <li key={title}>
                <h3 className="font-semibold">{`${index + 1}. ${title}`}</h3>
                <p className="mt-1.5 max-w-prose">{text}</p>
              </li>
            ))}
          </ol>
          <div className="mt-12 grid gap-x-10 gap-y-6 lg:grid-cols-2">
            <p className="max-w-prose">
              <span className="font-semibold">It can be wrong.</span> A link proves that the lines exist, not that the statement about
              them is right. Two models can also agree on a mistake, so read the lines before you rely on a result.
            </p>
            <p className="max-w-prose">
              <span className="font-semibold">It takes a few minutes.</span> Free AI models are slow. The file tree is ready in seconds,
              and every other part appears as soon as it is finished.
            </p>
          </div>
        </div>
      </section>

      <footer className="mt-auto border-t border-line text-sm">
        <div className={`flex flex-wrap items-center justify-between gap-x-8 py-4 ${wide}`}>
          <span className="font-semibold text-primary">
            <Logo />
          </span>
          <p className="py-2 text-secondary-dark">Runs on your computer. Results stay in its data folder.</p>
          <a href={SOURCE} className="inline-flex min-h-11 items-center font-semibold text-primary hover:underline">
            Source code on GitHub
          </a>
        </div>
      </footer>
    </>
  )
}
