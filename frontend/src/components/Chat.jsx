import { ArrowUp, LoaderCircle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { askQuestion, getChat } from '../api.js'
import Answer from './Answer.jsx'

const EXAMPLES = ['Where does the program start?', 'How are errors handled?', 'What do the tests cover?']

export default function Chat({ analysisId, open, onOpen }) {
  const [messages, setMessages] = useState(null)
  const [question, setQuestion] = useState('')
  const [waiting, setWaiting] = useState(null) // the question being answered
  const [error, setError] = useState(null)
  const end = useRef(null)

  useEffect(() => {
    let current = true
    getChat(analysisId)
      .then((result) => current && setMessages(result))
      .catch((problem) => current && (setMessages([]), setError(problem.message)))
    return () => {
      current = false
    }
  }, [analysisId])

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: 'nearest' })
  }, [messages, waiting])

  async function ask(text) {
    if (!text.trim() || waiting) return
    setWaiting(text.trim())
    setQuestion('')
    setError(null)
    try {
      const message = await askQuestion(analysisId, text.trim())
      setMessages((previous) => [...previous, message])
    } catch (problem) {
      setError(problem.message)
      setQuestion(text) // so it can be sent again without typing it
    } finally {
      setWaiting(null)
    }
  }

  function onKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      ask(question)
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">
        {!messages && <p className="text-secondary-dark">Loading chat...</p>}
        {messages?.length === 0 && !waiting && (
          <div className="max-w-prose">
            <p>Ask how something works or where it happens. Each answer shows the lines it is based on.</p>
            <ul className="mt-3">
              {EXAMPLES.map((example) => (
                <li key={example}>
                  <button type="button" onClick={() => ask(example)} className="min-h-11 text-left font-semibold text-primary hover:underline">
                    {example}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        <ol aria-label="Conversation" aria-live="polite" className="divide-y divide-line">
          {messages?.map((message) => (
            <li key={message.id} className="py-5 first:pt-0">
              <h3 className="mb-2 max-w-prose font-semibold break-words whitespace-pre-wrap">{message.question}</h3>
              <Answer message={message} open={open} onOpen={onOpen} />
            </li>
          ))}
          {waiting && (
            <li className="py-5 first:pt-0">
              <h3 className="mb-2 max-w-prose font-semibold break-words whitespace-pre-wrap">{waiting}</h3>
              <p className="flex items-center gap-2 text-secondary-dark">
                <LoaderCircle aria-hidden="true" size={16} className="motion-safe:animate-spin" />
                Reading the code
              </p>
            </li>
          )}
        </ol>
        <div ref={end} />
      </div>

      <form
        onSubmit={(event) => {
          event.preventDefault()
          ask(question)
        }}
        className="border-t border-line px-6 py-3"
      >
        {error && <p role="alert" className="mb-2 text-danger">{error}</p>}
        <label htmlFor="question" className="text-sm font-semibold">
          Question about this repository
        </label>
        <div className="mt-1 flex items-end gap-2">
          <textarea
            id="question"
            rows={2}
            maxLength={1000}
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={onKeyDown}
            className="min-h-11 min-w-0 flex-1 resize-none rounded border border-secondary bg-white px-3 py-2"
          />
          <button
            type="submit"
            disabled={!question.trim() || Boolean(waiting)}
            className="inline-flex min-h-11 items-center gap-2 rounded bg-primary px-4 font-semibold text-white transition-colors hover:bg-primary-dark disabled:cursor-not-allowed disabled:opacity-60"
          >
            Ask <ArrowUp aria-hidden="true" size={18} />
          </button>
        </div>
      </form>
    </div>
  )
}
