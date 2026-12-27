import { SourceLink, sameSource } from './Source.jsx'

// Each statement stands beside the code that supports it, like notes in the margin of a listing.
export default function Statement({ as: Tag = 'div', id, sources, open, onOpen, children }) {
  return (
    <Tag id={id} tabIndex={id && -1} className="grid scroll-mt-14 gap-x-8 gap-y-1 py-2 focus:outline-none @2xl:grid-cols-[minmax(0,65ch)_minmax(12rem,18rem)]">
      <div className="max-w-prose min-w-0">{children}</div>
      <div className="flex flex-wrap items-start gap-x-2 @2xl:flex-col">
        {sources.map((source, index) => (
          <SourceLink key={index} source={source} active={sameSource(source, open)} onOpen={onOpen} />
        ))}
      </div>
    </Tag>
  )
}
