import { useEffect, useState, useCallback, useRef } from 'react'
import { WS_BASE, API_BASE } from '../api'

// Vandalism request rate limiting.
const MAX_IN_FLIGHT = 3 // concurrency cap
const FLAG_THROTTLE_MS = 600 // min gap between new requests

// WikiPulse starter: shows edits pushed by the back end over a WebSocket,
// with a wiki filter and per-edit vandalism flags.
export default function LiveFeed() {
  const [edits, setEdits] = useState<any[]>([])
  const [wiki, setWiki] = useState('')
  const [flags, setFlags] = useState<Record<string, { flagged: boolean; reason: string }>>({})
  const [connected, setConnected] = useState(false)

  // Rate-limiting state for vandalism flagging.
  const inFlight = useRef<Set<string>>(new Set())
  const lastFlagAt = useRef(0)

  useEffect(() => {
    const ws = new WebSocket(`${WS_BASE}/ws`)
    ws.onopen = () => setConnected(true)
    ws.onclose = () => setConnected(false)
    ws.onmessage = (message) => {
      const edit = JSON.parse(message.data)
      setEdits((previous) => [edit, ...previous].slice(0, 200))
    }
    return () => ws.close()
  }, [])

  const flagEdit = useCallback(async (edit: any) => {
    try {
      const res = await fetch(`${API_BASE}/ai/vandalism`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ edit }),
      })
      const data = await res.json()
      setFlags((previous) => ({ ...previous, [edit.id ?? edit.title]: data }))
    } catch {
      // AI unavailable offline; row still shows without a flag.
    }
  }, [])

  useEffect(() => {
    // Flag newly arrived edits for vandalism, but LIMIT the request rate so a
    // fast live feed doesn't flood the backend/LLM:
    //   * throttle overall to ~1 new request per FLAG_THROTTLE_MS
    //   * concurrency cap MAX_IN_FLIGHT in-flight requests
    //   * only flag each edit once (tracked in `flags` + `inFlight`)
    //   * only ONE new request per render tick
    if (inFlight.current.size >= MAX_IN_FLIGHT) return
    const now = Date.now()
    if (now - lastFlagAt.current < FLAG_THROTTLE_MS) return

    for (const edit of edits) {
      const key = edit.id ?? edit.title
      if (key in flags || inFlight.current.has(key)) continue
      lastFlagAt.current = now
      inFlight.current.add(key)
      void flagEdit(edit).finally(() => inFlight.current.delete(key))
      break // only one new request per tick
    }
  }, [edits, flags, flagEdit])

  const shown = wiki
    ? edits.filter((edit) => edit.wiki === wiki)
    : edits

  return (
    <div className="live-feed" style={feedStyle}>
      <div style={feedHeaderStyle}>
        <h2 style={titleStyle}>Live feed</h2>
        <span
          style={{
            ...badgeStyle,
            background: connected ? '#22c55e' : '#ef4444',
          }}
        >
          {connected ? 'live' : 'disconnected'}
        </span>
      </div>
      <input
        data-testid="wiki-filter"
        style={inputStyle}
        placeholder="Filter by wiki, e.g. enwiki"
        value={wiki}
        onChange={(event) => setWiki(event.target.value.trim())}
      />
      <ul style={listStyle}>
        {shown.map((edit) => {
          const key = edit.id ?? edit.title
          const flag = flags[key]
          return (
            <li key={key} style={rowStyle}>
              <strong style={titleLinkStyle}>{edit.title}</strong>
              <span style={wikiSpanStyle}>{edit.wiki}</span>{' '}
              by {edit.user}
              {edit.bot && <span style={botStyle}>[bot]</span>}
              {flag && (
                <span style={flagStyle}>
                  {flag.flagged ? '⚠️ vandalism' : '✓ ok'}{' : '}
                  {flag.reason}
                </span>
              )}
              {edit.comment && <em style={commentStyle}> ({edit.comment})</em>}
            </li>
          )
        })}
      </ul>
      {shown.length === 0 && <p style={emptyStyle}>No edits for the selected wiki.</p>}
    </div>
  )
}

const feedStyle: React.CSSProperties = {
  border: '1px solid #cbd5e1',
  borderRadius: 8,
  padding: 12,
  background: '#f8fafc',
}
const feedHeaderStyle: React.CSSProperties = { display: 'flex', gap: 10, alignItems: 'center', marginBottom: 8 }
const titleStyle: React.CSSProperties = { margin: 0, fontSize: 18 }
const badgeStyle: React.CSSProperties = { fontSize: 12, padding: '2px 8px', borderRadius: 10, color: '#fff', fontWeight: 600 }
const inputStyle: React.CSSProperties = {
  width: '100%',
  padding: 6,
  marginBottom: 8,
  border: '1px solid #cbd5e1',
  borderRadius: 4,
  boxSizing: 'border-box',
}
const listStyle: React.CSSProperties = {
  listStyle: 'none',
  padding: 0,
  margin: 0,
  fontSize: 14,
  maxHeight: 480, // fixed height so the live feed doesn't grow unbounded
  overflowY: 'auto', // scroll within instead
  overscrollBehavior: 'contain',
}
const rowStyle: React.CSSProperties = { padding: '4px 6px', borderBottom: '1px solid #e2e8f0', display: 'flex', gap: 8, alignItems: 'baseline', flexWrap: 'wrap' }
const titleLinkStyle: React.CSSProperties = { color: '#0f766e', textDecoration: 'none', fontWeight: 600 }
const wikiSpanStyle: React.CSSProperties = { fontSize: 12, opacity: 0.7 }
const botStyle: React.CSSProperties = { fontSize: 11, opacity: 0.6 }
const flagStyle: React.CSSProperties = { fontSize: 12, marginLeft: 8 }
const commentStyle: React.CSSProperties = { opacity: 0.7, marginLeft: 6 }
const emptyStyle: React.CSSProperties = { color: '#64748b', fontStyle: 'italic', marginTop: 8 }
