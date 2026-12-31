// The questions and answers of one analysis. Kept outside the chat panel, so nothing is lost when the panel closes.
import { useEffect, useState } from 'react'
import { askQuestion, getChat } from '../api.js'
import { useAccount } from '../useAccount.jsx'

export function useChat(analysisId, ready) {
  const [messages, setMessages] = useState([])
  const [waiting, setWaiting] = useState(null)
  const [error, setError] = useState(null)
  const [draft, setDraft] = useState('')
  const { account, refresh } = useAccount()

  useEffect(() => {
    if (!ready) return
    let current = true
    getChat(analysisId).then(
      (earlier) => current && setMessages(earlier),
      (problem) => current && setError(problem.message),
    )
    return () => {
      current = false
    }
  }, [analysisId, ready])

  async function ask(text) {
    const question = text.trim()
    if (!question || waiting || !ready) return
    setWaiting(question)
    setDraft('')
    setError(null)
    try {
      const message = await askQuestion(analysisId, question)
      setMessages((previous) => [...previous, message])
    } catch (problem) {
      setError(problem.message)
      setDraft(text) // so it can be sent again without typing it
    } finally {
      setWaiting(null)
      refresh() // one question less for today
    }
  }

  const left = account ? Math.max(0, account.questions.limit - account.questions.used) : null
  return { ready, messages, waiting, error, draft, setDraft, ask, left }
}
