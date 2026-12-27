const LINK = /https?:\/\/[^\s<>"']+/g

// Addresses in a comment become links.
const withLinks = (text) => text.replace(LINK, (url) => `<a href="${url}" rel="noreferrer">${url}</a>`)

export default function Comments({ comments, members, onAdd }) {
  async function submit(event) {
    event.preventDefault()
    const form = event.target
    const fields = new FormData(form)
    if (await onAdd({ author: fields.get('author'), text: fields.get('text').trim() })) form.reset()
  }

  return (
    <section>
      <h2>Comments</h2>
      {comments.map((comment) => (
        <div key={comment.id}>
          <strong>{comment.author}</strong>
          <p dangerouslySetInnerHTML={{ __html: withLinks(comment.text) }} />
        </div>
      ))}
      <form onSubmit={submit}>
        <select name="author" aria-label="Your name">
          {members.map((member) => <option key={member}>{member}</option>)}
        </select>
        <textarea name="text" aria-label="Your comment" required maxLength={2000} />
        <button>Add comment</button>
      </form>
    </section>
  )
}
