// Gets the PDF and hands it to the browser. The server draws it when it is asked, which takes a few seconds for a large
// repository. A plain link would show nothing during that time, so this button says what is happening.
import { Download, LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { getReport } from '../api.js'

export default function DownloadReport({ id }) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState(null)

  async function download() {
    if (busy) return
    setBusy(true)
    setProblem(null)
    try {
      const { file, name } = await getReport(id)
      const link = document.createElement('a')
      link.href = URL.createObjectURL(file)
      link.download = name
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 60_000) // some browsers read it a little later
    } catch (reason) {
      setProblem(reason.message)
    }
    setBusy(false)
  }

  return (
    <>
      {problem && (
        <span role="alert" className="report-problem">
          {problem}
        </span>
      )}
      <button type="button" className="link" onClick={download} aria-busy={busy}>
        {busy ? (
          <LoaderCircle aria-hidden="true" size={16} className="turning" />
        ) : (
          <Download aria-hidden="true" size={16} />
        )}
        <span>
          {busy ? 'Making' : 'Download'} <span className="not-on-phones">PDF</span>
        </span>
      </button>
    </>
  )
}
