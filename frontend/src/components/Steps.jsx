import { Check, Circle, CircleAlert, LoaderCircle, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { isFinished } from '../api.js'
import { clock, stepsOf } from '../steps.js'

const LOOK = {
  waiting: [Circle, 'waiting'],
  running: [LoaderCircle, 'in progress'],
  done: [Check, 'done'],
  partial: [CircleAlert, 'partly done'],
  failed: [X, 'did not finish'],
}

export default function Steps({ progress }) {
  const running = !isFinished(progress.status)
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (!running) return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [running])

  return (
    <ol className="steps" aria-label="Steps">
      {stepsOf(progress, now).map(({ label, status, detail, seconds }) => {
        const [Icon, words] = LOOK[status]
        return (
          <li key={label} className={`step step-${status}`}>
            <Icon aria-hidden="true" size={18} className={status === 'running' ? 'turning' : ''} />
            <div>
              <p className="step-name">
                {label}
                <span className="sr-only">, {words}</span>
              </p>
              {detail && <p className="step-detail">{detail}</p>}
            </div>
            {seconds > 0 && <span className="step-time">{clock(seconds)}</span>}
          </li>
        )
      })}
    </ol>
  )
}
