/**
 * A server-sent event stream that is open only while the page is visible.
 *
 * A stream held open by a hidden tab (a phone in a pocket, a tab in the background)
 * costs battery and data for updates nobody sees. Hidden: the stream closes. Visible
 * again: it reopens and `onResume` runs, so the caller can catch up on what it missed.
 */
export interface VisibleEventSourceHandlers {
  onMessage: (event: MessageEvent) => void
  onOpen?: () => void
  onError?: () => void
  onResume?: () => void
}

export function visibleEventSource(
  url: string,
  handlers: VisibleEventSourceHandlers,
): { stop: () => void; supported: boolean } {
  if (typeof EventSource === 'undefined' || typeof document === 'undefined') {
    return { stop: () => {}, supported: false }
  }
  let source: EventSource | null = null
  const open = () => {
    if (source) return
    source = new EventSource(url, { withCredentials: true })
    source.onmessage = handlers.onMessage
    source.onopen = () => handlers.onOpen?.()
    source.onerror = () => handlers.onError?.()
  }
  const close = () => {
    source?.close()
    source = null
  }
  const visibility = () => {
    if (document.hidden) {
      close()
    } else if (!source) {
      open()
      handlers.onResume?.()
    }
  }
  if (!document.hidden) open()
  document.addEventListener('visibilitychange', visibility)
  return {
    supported: true,
    stop: () => {
      document.removeEventListener('visibilitychange', visibility)
      close()
    },
  }
}
