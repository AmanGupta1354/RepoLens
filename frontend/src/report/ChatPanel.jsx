import { ArrowUp, LoaderCircle } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Link } from 'react-router'
import Answer from './Answer.jsx'

const EXAMPLES = ['What problem does this project solve?', 'How does it work, step by step?', 'How are errors handled?']

const FEW = 5 // from here on the panel says how many questions are left

function Conversation({ chat, ...links }) {
  const { messages, waiting, error, draft, setDraft, ask, ready, left } = chat
  const list = useRef(null)
  const newest = useRef(null)

  useEffect(() => {
    if (newest.current) list.current.scrollTop = newest.current.offsetTop // begin at the question, not at the end
  }, [messages, waiting])

  function onKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      ask(draft)
    }
  }

  const empty = messages.length === 0 && !waiting
  return (
    <>
      <div ref={list} className="chat-list">
        {empty && (
          <>
            <p className="muted">Ask what it is for, how something works or where it happens. Each answer shows the lines it is based on.</p>
            <ul className="chat-examples">
              {EXAMPLES.map((example) => (
                <li key={example}>
                  <button type="button" className="link" onClick={() => ask(example)} disabled={!ready}>
                    {example}
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
        <ol aria-label="Conversation" aria-live="polite">
          {messages.map((message, index) => (
            <li key={message.id} ref={!waiting && index === messages.length - 1 ? newest : null}>
              <h3>{message.question}</h3>
              <Answer message={message} {...links} />
            </li>
          ))}
          {waiting && (
            <li ref={newest}>
              <h3>{waiting}</h3>
              <p className="muted chat-waiting">
                <LoaderCircle aria-hidden="true" size={16} className="turning" /> Reading the code
              </p>
            </li>
          )}
        </ol>
      </div>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          ask(draft)
        }}
      >
        {error && (
          <p role="alert" className="problem small">
            {error}
          </p>
        )}
        {left !== null && left <= FEW && !error && (
          <p className="muted small">
            {left} {left === 1 ? 'question' : 'questions'} left today
          </p>
        )}
        <label htmlFor="question" className="sr-only">
          Question about this repository
        </label>
        <div className="chat-field">
          <textarea
            id="question"
            rows={2}
            maxLength={1000}
            value={draft}
            disabled={!ready}
            placeholder={ready ? 'Ask about the code' : 'Preparing the search'}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
          />
          <button
            type="submit"
            className="chat-send"
            disabled={!draft.trim() || Boolean(waiting) || !ready}
            aria-label="Ask"
            title="Ask"
          >
            <ArrowUp aria-hidden="true" size={18} />
          </button>
        </div>
      </form>
    </>
  )
}

// The sample has no server behind it, so it has no chat.
export default function ChatPanel({ chat, ...links }) {
  return (
    <section aria-label="Ask this repo" className="chat">
      <h2>Ask this repo</h2>
      {chat ? (
        <Conversation chat={chat} {...links} />
      ) : (
        <div className="chat-list">
          <p className="muted">
            This is a saved sample, so questions are switched off. They work in the report of any repository you analyze.
          </p>
          <Link to="/" className="link">
            Analyze a repository
          </Link>
        </div>
      )}
    </section>
  )
}
