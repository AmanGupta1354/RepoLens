import { useEffect } from 'react'

// Names the page in the browser tab.
export function useTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} - RepoLens` : 'RepoLens'
  }, [title])
}
