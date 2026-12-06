import { useEffect, useState } from 'react'
import LiveFeed from './components/LiveFeed'
import StatsPanel from './components/StatsPanel'
import PulseSummary from './components/PulseSummary'
import type { EditEvent } from './types'
import { WS_BASE } from './api'

export default function App() {
  const [recentEdits, setRecentEdits] = useState<EditEvent[]>([])
  const [connected, setConnected] = useState(false)

  useEffect(() => {
    const ws = new WebSocket(`${WS_BASE}/ws`)
    ws.onopen = () => setConnected(true)
    ws.onclose = () => setConnected(false)
    ws.onmessage = (message) => {
      const edit = JSON.parse(message.data)
      setRecentEdits((previous) => [edit, ...previous].slice(0, 100))
    }
    return () => ws.close()
  }, [])

  return (
    <div style={appStyle}>
      <header style={headerStyle}>
        <h1 style={h1Style}>WikiPulse <span style={subStyle}>· live Wikipedia dashboard</span></h1>
        <div style={statusStyle}>
          {connected ? '●' : '○'} Back end {connected ? 'connected' : 'disconnected'}
        </div>
      </header>
      <div style={gridStyle}>
        <section style={sectionStyle}>
          <StatsPanel />
          <PulseSummary recentEdits={recentEdits} />
        </section>
        <section style={feedSectionStyle}>
          <LiveFeed />
        </section>
      </div>
    </div>
  )
}

const appStyle: React.CSSProperties = {
  fontFamily: 'system-ui, -apple-system, sans-serif',
  maxWidth: 1100,
  margin: '0 auto',
  padding: 24,
  color: '#1e293b',
}
const headerStyle: React.CSSProperties = { display: 'flex', alignItems: 'center', gap: 14, marginBottom: 22 }
const h1Style: React.CSSProperties = { margin: 0, fontSize: 26 }
const subStyle: React.CSSProperties = { fontSize: 18, color: '#64748b', marginLeft: 6 }
const statusStyle: React.CSSProperties = { marginLeft: 'auto', fontSize: 13, color: '#64748b' }
const gridStyle: React.CSSProperties = { display: 'grid', gridTemplateColumns: '1fr 340px', gap: 22 }
const sectionStyle: React.CSSProperties = { display: 'flex', flexDirection: 'column', gap: 14 }
const feedSectionStyle: React.CSSProperties = { display: 'flex', flexDirection: 'column', gap: 14 }
