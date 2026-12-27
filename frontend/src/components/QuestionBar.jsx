import { ArrowUp, LoaderCircle, MessagesSquare, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { askQuestion, getChat } from '../api.js'
import Answer from './Answer.jsx'

const EXAMPLES = ['Where does the program start?', 'How are errors handled?', 'What do the tests cover?']

// Stays at the bottom of every tab. The answers open above it, so the page being read stays where it is.
export default function QuestionBar({ analysisId, ready, open, onOpen }) {
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [waiting, setWaiting] = useState(null) // the question being answered
  const [error, setError] = useState(null)
  const [shown, setShown] = useState(false)
  const list = useRef(null)
  const newest = useRef(null)

  useEffect(() => {
    if (!ready) return
    let current = true
    getChat(analysisId)
      .then((earlier) => current && setMessages(earlier))
      .catch((problem) => current && setError(problem.message))
    return () => {
      current = false
    }
  }, [analysisId, ready])

  useEffect(() => {
    if (shown && newest.current) list.current.scrollTop = newest.current.offsetTop // begin at the question, not at the end
  }, [messages, waiting, shown])

  async function ask(text) {
    if (!text.trim() || waiting || !ready) return
    setWaiting(text.trim())
    setQuestion('')
    setError(null)
    setShown(true)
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

  const items = [...messages, ...(waiting ? [{ id: 'waiting', question: waiting }] : [])]
  return (
    <section aria-label="Questions about this repository" className="border-t border-line-dark bg-white">
      {shown && (
        <div id="answers" className="flex max-h-[45dvh] flex-col border-b border-line px-4 sm:px-6">
          <div className="mx-auto flex w-full max-w-4xl items-center justify-between border-b border-line">
            <h2 className="font-semibold">Questions and answers</h2>
            <button type="button" onClick={() => setShown(false)} className="inline-flex min-h-11 items-center gap-1 text-sm font-semibold text-primary hover:underline">
              <X aria-hidden="true" size={16} /> Hide
            </button>
          </div>
          <div ref={list} className="relative mx-auto min-h-0 w-full max-w-4xl flex-1 overflow-y-auto">
            {items.length === 0 && (
              <>
                <p className="pt-4">Ask how something works or where it happens. Each answer shows the lines it is based on.</p>
                <ul className="mt-2 pb-3">
                  {EXAMPLES.map((example) => (
                    <li key={example}>
                      <button type="button" onClick={() => ask(example)} className="min-h-11 text-left font-semibold text-primary hover:underline">
                        {example}
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )}
            <ol aria-label="Conversation" aria-live="polite" className="divide-y divide-line">
              {items.map((item, index) => (
                <li key={item.id} ref={index === items.length - 1 ? newest : null} className="py-4">
                  <h3 className="mb-2 max-w-prose font-semibold break-words whitespace-pre-wrap">{item.question}</h3>
                  {item.answer === undefined ? (
                    <p className="flex items-center gap-2 text-secondary-dark">
                      <LoaderCircle aria-hidden="true" size={16} className="motion-safe:animate-spin" />
                      Reading the code
                    </p>
                  ) : (
                    <Answer message={item} open={open} onOpen={onOpen} />
                  )}
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}

      <form
        onSubmit={(event) => {
          event.preventDefault()
          ask(question)
        }}
        className="px-4 py-2.5 sm:px-6"
      >
        {error && <p role="alert" className="mx-auto mb-2 max-w-4xl text-danger">{error}</p>}
        <div className="mx-auto flex max-w-4xl items-end gap-2">
          <label htmlFor="question" className="sr-only">
            Question about this repository
          </label>
          <textarea
            id="question"
            rows={1}
            maxLength={1000}
            value={question}
            disabled={!ready}
            placeholder={ready ? 'Ask about the code' : 'Preparing the search'}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={onKeyDown}
            className="field-sizing-content max-h-32 min-h-11 min-w-0 flex-1 resize-none rounded border border-secondary bg-white px-3 py-2.5 leading-5 placeholder:text-secondary-dark disabled:bg-paper"
          />
          <button
            type="submit"
            disabled={!question.trim() || Boolean(waiting) || !ready}
            className="inline-flex min-h-11 items-center gap-2 rounded bg-primary px-4 font-semibold text-white transition-colors hover:bg-primary-dark disabled:cursor-not-allowed disabled:opacity-60"
          >
            Ask <ArrowUp aria-hidden="true" size={18} />
          </button>
          <button
            type="button"
            onClick={() => setShown(!shown)}
            disabled={!ready}
            aria-expanded={shown}
            aria-controls="answers"
            className="inline-flex min-h-11 items-center gap-2 px-2 text-sm font-semibold text-primary hover:underline disabled:opacity-60"
          >
            <MessagesSquare aria-hidden="true" size={18} />
            <span className="sr-only sm:not-sr-only">{messages.length ? 'Answers' : 'Examples'}</span>{' '}
            {messages.length > 0 && <span>{messages.length}</span>}
          </button>
        </div>
      </form>
    </section>
  )
}
