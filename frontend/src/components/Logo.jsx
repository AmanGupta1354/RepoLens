// Three lines of code, one of them marked: that is what RepoLens does. The same drawing is in public/favicon.svg.
export default function Logo() {
  return (
    <span className="inline-flex items-center gap-2.5">
      <svg aria-hidden="true" viewBox="0 0 24 24" className="size-6">
        <rect width="24" height="24" rx="4" className="fill-primary" />
        <path d="M5 6.5h9M5 17.5h11" strokeWidth="2" className="stroke-white" />
        <path d="M3 9.5h18v5H3z" className="fill-accent" />
        <path d="M5 12h12" strokeWidth="2" className="stroke-ink" />
      </svg>
      RepoLens
    </span>
  )
}
