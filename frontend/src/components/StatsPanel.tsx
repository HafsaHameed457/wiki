import { useEffect, useState } from 'react'
import { Stats, fetchStats } from '../api'

export default function StatsPanel() {
  const [stats, setStats] = useState<Stats | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let running = true
    const load = async () => {
      try {
        setStats(await fetchStats())
      } catch {
        setStats(null)
      } finally {
        if (running) setLoading(false)
      }
    }
    load()
    const timer = setInterval(load, 2000)
    return () => {
      running = false
      clearInterval(timer)
    }
  }, [])

  if (loading) return <div style={cardStyle}>Loading stats…</div>
  if (!stats)
    return <div style={cardStyle}>Unable to reach the back end. Is it running on port 8000?</div>

  return (
    <div style={cardStyle}>
      <h2 style={sectionTitle}>Live statistics</h2>
      <div style={statRowStyle}>
        <div style={statStyle}>
          <div style={statValueStyle}>{stats.edits_per_minute}</div>
          <div style={statLabelStyle}>edits per minute</div>
        </div>
        <div style={statStyle}>
          <div style={statValueStyle}>{stats.total}</div>
          <div style={statLabelStyle}>events tracked</div>
        </div>
      </div>
      <h3 style={subTitle}>Top 10 most-edited pages (last 5 minutes)</h3>
      <table style={tableStyle}>
        <thead>
          <tr style={rowStyle}>
            <th style={cellStyle}>#</th>
            <th style={cellStyle}>Page</th>
            <th style={{ ...cellStyle, textAlign: 'right' }}>Edits</th>
          </tr>
        </thead>
        <tbody>
          {(stats.top_pages ?? []).map(([title, count], i) => (
            <tr key={i} style={rowStyle}>
              <td style={cellStyle}>{i + 1}</td>
              <td style={cellStyle}>{title}</td>
              <td style={{ ...cellStyle, textAlign: 'right' }}>
                {count}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3 style={subTitle}>Activity by wiki</h3>
      <div style={wikiListStyle}>
        {Object.entries(stats.wiki_counts)
          .sort((a, b) => b[1] - a[1])
          .map(([wiki, count]) => (
            <div key={wiki} style={wikiItemStyle}>
              <span>{wiki}</span>
              <span style={{ float: 'right' }}>{count}</span>
            </div>
          ))}
      </div>
    </div>
  )
}

const cardStyle: React.CSSProperties = {
  border: '1px solid #cbd5e1',
  borderRadius: 8,
  padding: 16,
  background: '#fff',
}
const sectionTitle: React.CSSProperties = { margin: '0 0 12px 0', fontSize: 20 }
const subTitle: React.CSSProperties = { margin: '16px 0 8px 0', fontSize: 15, color: '#475569' }
const statRowStyle: React.CSSProperties = { display: 'flex', gap: 24, marginBottom: 16 }
const statStyle: React.CSSProperties = {}
const statValueStyle: React.CSSProperties = { fontSize: 30, fontWeight: 700, color: '#0f766e' }
const statLabelStyle: React.CSSProperties = { fontSize: 13, color: '#64748b' }
const tableStyle: React.CSSProperties = { width: '100%', borderCollapse: 'collapse', fontSize: 14 }
const rowStyle: React.CSSProperties = { borderBottom: '1px solid #e2e8f0' }
const cellStyle: React.CSSProperties = { padding: '6px 8px', textAlign: 'left' }
const wikiListStyle: React.CSSProperties = { maxHeight: 160, overflowY: 'auto', border: '1px solid #e2e8f0', borderRadius: 4, padding: 4 }
const wikiItemStyle: React.CSSProperties = { padding: '4px 8px', fontSize: 13, borderBottom: '1px solid #f1f5f9' }
