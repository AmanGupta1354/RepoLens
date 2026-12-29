// Five real files of the repository as a deck of cards. The front card is swept by a line, shows what RepoLens found out
// about the file, flies out to the right and comes back at the end of the deck with the next file.
// The backend reports its progress per stage and not per file, so the cards never claim "reading this file now".
import { Pause, Play } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { getFile } from '../api.js'
import { useReducedMotion } from '../useMedia.js'

const CARDS = 5
const LINES = 9

const TIME = { scan: 2300, result: 1700, leave: 850 }
const STILL_TIME = 7000 // without motion, a card is simply replaced
const NEXT = { scan: 'result', result: 'leave', leave: 'scan' }

// Code files in the order of their importance. Before the ranking is ready, all files that were read.
function queueOf(files) {
  const ranked = files.filter((file) => file.file_id)
  return ranked.length > 0 ? ranked : files.filter((file) => !file.skip_reason && file.size > 0)
}

const isUseful = (symbol) => symbol.end_line - symbol.start_line >= 2

function snippetOf({ text, symbols }) {
  const lines = (text ?? '').replace(/\n$/, '').split('\n')
  const first = Math.max(0, Math.min((symbols.find(isUseful)?.start_line ?? 1) - 1, lines.length - LINES))
  return lines.slice(first, first + LINES).map((line, index) => ({ number: first + index + 1, line }))
}

function Facts({ file, content, rank, ranked }) {
  const count = content.symbols.length
  return (
    <>
      <p>
        {count === 0 ? 'No functions or classes' : count === 1 ? '1 function or class' : `${count} functions and classes`}
        {file.file_id && rank >= 0 && `, number ${rank + 1} of ${ranked} by importance`}
      </p>
      {file.note && <p className="card-note">{file.note}</p>}
    </>
  )
}

export default function CardDeck({ analysisId, files }) {
  const queue = useMemo(() => queueOf(files), [files])
  const [deck, setDeck] = useState(() => Array(CARDS).fill(null)) // what is on each card
  const [turn, setTurn] = useState(0) // how many cards have left; card `turn % CARDS` is in front
  const [phase, setPhase] = useState('scan')
  const [paused, setPaused] = useState(false)
  const [contents, setContents] = useState({})
  const asked = useRef(new Set())
  const still = useReducedMotion()

  const front = turn % CARDS
  const frontPath = deck[front]
  const ready = frontPath !== null && frontPath in contents

  const next = useRef(0) // place in the queue of the file for the next card
  const deal = () => queue[next.current++ % queue.length].path

  // Fills the deck when the files arrive, and again when they are ranked. The front card stays, because it is being read.
  const ranked = queue.some((file) => file.file_id)
  useEffect(() => {
    if (queue.length === 0) return
    next.current = 0
    const cards = [...deck]
    for (let slot = frontPath === null ? 0 : 1; slot < CARDS; slot++) cards[(front + slot) % CARDS] = deal()
    setDeck(cards)
  }, [queue.length > 0, ranked])

  useEffect(() => {
    for (const path of deck) {
      if (path === null || asked.current.has(path)) continue
      asked.current.add(path)
      const keep = (content) => setContents((known) => ({ ...known, [path]: content }))
      getFile(analysisId, path).then(keep, () => keep('failed'))
    }
  }, [analysisId, deck])

  useEffect(() => {
    if (!ready || paused) return
    const timer = setTimeout(
      () => {
        if (still || phase === 'leave') {
          const path = deal()
          setDeck((cards) => cards.map((old, index) => (index === front ? path : old)))
          setTurn(turn + 1)
        }
        setPhase(still ? 'scan' : NEXT[phase])
      },
      still ? STILL_TIME : TIME[phase],
    )
    return () => clearTimeout(timer)
  }, [ready, paused, still, phase, front, turn, queue])

  return (
    <div>
      <div className="deck">
        {deck.map((path, index) => {
          const slot = (index - front + CARDS) % CARDS
          const file = files.find((one) => one.path === path)
          const content = path === null ? undefined : contents[path]
          const isFront = slot === 0
          const place = phase === 'leave' ? (isFront ? 'card-leaves' : `card-${slot - 1}`) : `card-${slot}`
          return (
            <article key={index} className={`card ${place}`} aria-hidden={!isFront}>
              <h2 className="card-name">{path ?? 'Waiting for the files'}</h2>
              <div className="card-code">
                {content && content !== 'failed'
                  ? snippetOf(content).map(({ number, line }) => (
                      <div key={number}>
                        <span>{number}</span>
                        {line}
                      </div>
                    ))
                  : path === null && <p className="muted">The files appear here as soon as they are downloaded.</p>}
                {content === 'failed' && <p className="muted">This file could not be loaded.</p>}
              </div>
              <div className={`card-facts ${isFront && (phase !== 'scan' || still) ? 'card-facts-shown' : ''}`}>
                {file && content && content !== 'failed' && (
                  <Facts file={file} content={content} rank={queue.indexOf(file)} ranked={queue.length} />
                )}
              </div>
              {isFront && phase === 'scan' && ready && !still && <div className={`card-scan ${paused ? 'card-paused' : ''}`} />}
            </article>
          )
        })}
      </div>
      <div className="deck-foot">
        <p className="muted small">
          {ranked ? 'Files of this repository, the most important first.' : 'Files of this repository.'}
        </p>
        {queue.length > 0 && (
          <button type="button" className="link small" onClick={() => setPaused(!paused)}>
            {paused ? <Play aria-hidden="true" size={15} /> : <Pause aria-hidden="true" size={15} />}
            {paused ? 'Go on' : 'Pause'}
          </button>
        )}
      </div>
    </div>
  )
}
