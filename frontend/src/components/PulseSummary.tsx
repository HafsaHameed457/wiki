import { useState } from 'react'
import { pulseSummary } from '../api'
import type { EditEvent } from '../types'

export default function PulseSummary({ recentEdits }: { recentEdits: EditEvent[] }) {
  const [summary, setSummary] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const generate = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await pulseSummary(recentEdits)
      setSummary(data.summary)
    } catch (err: any) {
      setError(`Summary unavailable: ${err.message}`)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={cardStyle}>
      <h2 style={titleStyle}>Pulse summary (AI)</h2>
      <button style={buttonStyle} onClick={generate} disabled={loading}>
        {loading ? 'Generating…' : 'Generate summary'}
      </button>
      {error && <p style={errorStyle}>{error}</p>}
      {summary && <p style={summaryStyle}>{summary}</p>}
      {!summary && !error && <p style={hintStyle}>Click to generate a plain-English summary of what is trending.</p>}
    </div>
  )
}

const cardStyle: React.CSSProperties = {
  border: '1px solid #cbd5e1',
  borderRadius: 8,
  padding: 16,
  background: '#fff',
  marginBottom: 16,
}
const titleStyle: React.CSSProperties = { margin: '0 0 10px 0', fontSize: 18 }
const buttonStyle: React.CSSProperties = {
  padding: '8px 14px',
  border: '1px solid #cbd5e1',
  borderRadius: 6,
  background: '#fff',
  cursor: 'pointer',
  fontSize: 14,
}
const errorStyle: React.CSSProperties = { color: '#ef4444', fontSize: 13, marginTop: 8 }
const summaryStyle: React.CSSProperties = { color: '#334155', marginTop: 8, lineHeight: 1.5 }
const hintStyle: React.CSSProperties = { color: '#64748b', fontStyle: 'italic', marginTop: 8 }
