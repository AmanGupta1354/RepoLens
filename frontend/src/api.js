// All requests to the backend. Errors carry a message that can be shown as it is.
async function reach(path, options) {
  let response
  try {
    response = await fetch(path, options)
  } catch {
    throw new Error('Could not reach the RepoLens server. Check that it is running.')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = typeof body?.detail === 'string' ? body.detail : null
    throw new Error(detail ?? `The RepoLens server had a problem (error ${response.status}). Check that it is running.`)
  }
  return response
}

const request = async (path, options) => (await reach(path, options)).json().catch(() => null)

const send = (path, body) =>
  request(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

const analysisUrl = (id) => `/api/analyses/${encodeURIComponent(id)}`

export const getHealth = () => request('/api/health')

export const startAnalysis = (url) => send('/api/analyses', { url })

export const cancelAnalysis = (id) => send(`${analysisUrl(id)}/cancel`, {})

export const getAnalysis = (id) => request(analysisUrl(id))

// The report as a PDF, with the file name that the server chose.
export async function getReport(id) {
  const response = await reach(`${analysisUrl(id)}/report.pdf`)
  const name = response.headers.get('content-disposition')?.match(/filename="([^"]+)"/)?.[1]
  return { file: await response.blob(), name: name ?? 'report.pdf' }
}

export const getFile = (id, path) => request(`${analysisUrl(id)}/files/${path.split('/').map(encodeURIComponent).join('/')}`)

export const getChat = (id) => request(`${analysisUrl(id)}/chat`)

export const askQuestion = (id, question) => send(`${analysisUrl(id)}/chat`, { question })

// The sample is a real result, saved as files by scripts/export_sample.py. It needs no backend.
export const getSample = () => request('/sample/report.json')
export const getSampleFiles = () => request('/sample/files.json')

const FINISHED = ['complete', 'partial', 'failed', 'interrupted', 'cancelled']

export const isFinished = (status) => FINISHED.includes(status)

// A finished analysis has a report. One that failed or was stopped has only what was ready by then.
export const hasReport = (status) => status === 'complete' || status === 'partial'

// Calls onProgress on every update, and onLost when the server is gone. The browser then tries again by itself.
// Returns a function that stops listening.
export function followAnalysis(id, onProgress, onLost) {
  const source = new EventSource(`${analysisUrl(id)}/events`)
  source.addEventListener('progress', (event) => {
    const progress = JSON.parse(event.data)
    if (isFinished(progress.status)) source.close() // otherwise the browser reconnects
    onProgress(progress)
  })
  source.addEventListener('error', onLost)
  return () => source.close()
}
