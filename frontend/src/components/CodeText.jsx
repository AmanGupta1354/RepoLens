// Shows `names in backticks` and names_like_this as code. Everything else stays plain text: it comes from a model
// that has read a stranger's code, so no Markdown and no HTML.
const CODE = /(`[^`\n]+`|\b\w*[^\W_]_\w+(?:\(\))?)/

export default function CodeText({ text }) {
  return text.split(CODE).map((part, index) =>
    index % 2 ? (
      <code key={index} className="font-mono text-[0.875em] [overflow-wrap:anywhere]">
        {part.replace(/^`|`$/g, '')}
      </code>
    ) : (
      part
    ),
  )
}
