// The pipeline has 13 stages. A reader cares about six steps, so this joins the stages that belong together.
import { isFinished } from './api.js'

const STEPS = [
  ['Read the code', ['download', 'secrets', 'parse', 'map']],
  ['Explain the project', ['notes', 'explanation']],
  ['Map the architecture', ['architecture']],
  ['Write the summary', ['summary']],
  ['Check the findings', ['scan', 'review', 'verify']],
  ['Prepare chat', ['index', 'vectors']],
]

const DOING = {
  download: 'Downloading the repository',
  secrets: 'Hiding keys and passwords',
  parse: 'Reading functions, classes and imports',
  map: 'Connecting and ranking the files',
  index: 'Making the code searchable by words',
  vectors: 'Making the code searchable by meaning',
  notes: 'Describing the main files',
  summary: 'Writing what it is, why it exists and how it works',
  architecture: 'Choosing the main parts',
  scan: 'Running the code scanners',
  explanation: 'Writing one chapter for each thing it does',
  review: 'Reading the main files for problems',
  verify: 'Trying to disprove each finding',
}

const isOver = ({ status }) => status === 'done' || status === 'partial' || status === 'failed'

function secondsOf({ started_at: start, finished_at: end }, now) {
  if (!start) return 0
  return Math.max(0, ((end ? Date.parse(end) : now) - Date.parse(start)) / 1000)
}

function statusOf(stages, stopped) {
  if (stages.some((stage) => stage.status === 'running')) return stopped ? 'failed' : 'running'
  if (stages.every((stage) => stage.status === 'waiting')) return 'waiting'
  if (stages.some((stage) => stage.status === 'waiting')) return stopped ? 'failed' : 'waiting' // it goes on later
  if (stages.every((stage) => stage.status === 'done')) return 'done'
  return stages.at(-1).status === 'failed' ? 'failed' : 'partial'
}

// An analysis from an older version of RepoLens can have fewer stages.
export function stepsOf({ stages, status }, now) {
  return STEPS.flatMap(([label, names]) => {
    const own = names.flatMap((name) => stages.find((stage) => stage.name === name) ?? [])
    if (own.length === 0) return []
    const running = own.find((stage) => stage.status === 'running')
    const problem = own.find((stage) => stage.status === 'failed' || stage.status === 'partial')
    const last = own.findLast(isOver)
    return {
      label,
      status: statusOf(own, isFinished(status)),
      detail: running ? DOING[running.name] : problem?.detail || last?.detail || '',
      seconds: own.reduce((sum, stage) => sum + secondsOf(stage, now), 0),
    }
  })
}

export const clock = (seconds) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`

// What a partial result is missing, in the words of the steps.
export const unfinished = (progress) =>
  stepsOf(progress, 0).filter((step) => step.status === 'failed' || step.status === 'partial')
