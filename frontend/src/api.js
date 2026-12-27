// All requests to the backend. Errors carry a message that can be shown as it is.

async function request(path, options) {
  let response
  try {
    response = await fetch(path, options)
  } catch {
    throw new Error('Could not reach the RepoLens server. Check that it is running.')
  }
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = typeof body?.detail === 'string' ? body.detail : null
    throw new Error(detail ?? `The RepoLens server had a problem (error ${response.status}). Check that it is running.`)
  }
  return body
}

export const getHealth = () => request('/api/health')

export const startAnalysis = (url) =>
  request('/api/analyses', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  })

export const getAnalysis = (id) => request(`/api/analyses/${encodeURIComponent(id)}`)

export const reportUrl = (id) => `/api/analyses/${encodeURIComponent(id)}/report.md`

export const getFile = (id, path) =>
  request(`/api/analyses/${encodeURIComponent(id)}/files/${path.split('/').map(encodeURIComponent).join('/')}`)

export const getChat = (id) => request(`/api/analyses/${encodeURIComponent(id)}/chat`)

export const askQuestion = (id, question) =>
  request(`/api/analyses/${encodeURIComponent(id)}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })

export const FINISHED = ['complete', 'partial', 'failed', 'interrupted']

// Calls onProgress on every update, and onLost when the server is gone. The browser then tries again by itself.
// Returns a function that stops listening.
export function followAnalysis(id, onProgress, onLost) {
  const source = new EventSource(`/api/analyses/${encodeURIComponent(id)}/events`)
  source.addEventListener('progress', (event) => {
    const progress = JSON.parse(event.data)
    if (FINISHED.includes(progress.status)) source.close() // otherwise the browser reconnects
    onProgress(progress)
  })
  source.addEventListener('error', onLost)
  return () => source.close()
}
