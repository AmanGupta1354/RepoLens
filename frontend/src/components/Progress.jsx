import { Check, Circle, CircleAlert, LoaderCircle, X } from 'lucide-react'

export const LABELS = {
  download: 'Download the repository',
  secrets: 'Find and hide secrets',
  parse: 'Read functions, classes and imports',
  map: 'Connect and rank the files',
  index: 'Make the code searchable by words',
  vectors: 'Make the code searchable by meaning',
  notes: 'Describe the main files',
  summary: 'Write the overview',
  architecture: 'Draw the architecture',
  scan: 'Run the code scanners',
  explanation: 'Explain each part in detail',
  review: 'Review the main files',
  verify: 'Try to disprove each finding',
}
const ICONS = {
  waiting: <Circle size={16} className="text-line-dark" />,
  running: <LoaderCircle size={16} className="text-primary motion-safe:animate-spin" />,
  done: <Check size={16} className="text-primary" />,
  partial: <CircleAlert size={16} className="text-danger" />,
  failed: <X size={16} className="text-danger" />,
}
const STATUS_WORDS = { waiting: 'waiting', running: 'in progress', done: 'done', partial: 'partly done', failed: 'failed' }

function seconds({ started_at: start, finished_at: end }) {
  return start && end ? `${((new Date(end) - new Date(start)) / 1000).toFixed(1)} s` : ''
}

export default function Progress({ stages }) {
  return (
    <ol aria-label="Progress" className="max-w-4xl divide-y divide-line border-y border-line" aria-live="polite">
      {stages.map((stage) => (
        <li key={stage.name} className="flex flex-wrap items-center gap-x-3 py-2 text-sm">
          <span aria-hidden="true">{ICONS[stage.status]}</span>
          <span className={stage.status === 'waiting' ? 'text-secondary-dark' : ''}>{LABELS[stage.name] ?? stage.name}</span>
          <span className="sr-only">{STATUS_WORDS[stage.status]}</span>
          <span className="min-w-0 break-words text-secondary-dark">{stage.detail}</span>
          <span className="ml-auto font-mono text-secondary-dark">{seconds(stage)}</span>
        </li>
      ))}
    </ol>
  )
}
