import { useCallback, useEffect, useState } from 'react'

/**
 * Reusable async data-fetching hook with loading/error states,
 * AbortController cleanup, and manual reload support.
 */
export function useAsyncData(fetcher) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const reload = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const result = await fetcher()
      setData(result)
      return result
    } catch (err) {
      setError(err)
      return null
    } finally {
      setLoading(false)
    }
  }, [fetcher])

  useEffect(() => {
    const controller = new AbortController()

    fetcher(controller.signal)
      .then((result) => {
        setData(result)
        setError(null)
        setLoading(false)
      })
      .catch((err) => {
        if (err?.name === 'AbortError') return
        setError(err)
        setLoading(false)
      })

    return () => controller.abort()
  }, [fetcher])

  return { data, setData, loading, error, setError, reload }
}
