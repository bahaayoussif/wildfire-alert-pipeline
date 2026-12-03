import React, { useEffect, useMemo, useState } from 'react'
import { get } from './api'
import { Stat } from './ui'
import MapView from './MapView'

const COLOR = { high: '#c0392b', medium: '#d98a1f', low: '#2f6f4f' }
const RANK = { low: 0, medium: 1, high: 2 }
const PAGE = 50 // alert rows per page
const whole = (n) => n.toLocaleString(undefined, { maximumFractionDigits: 0 })

export default function App() {
  const [summary, setSummary] = useState(null)
  const [events, setEvents] = useState([])
  const [alerts, setAlerts] = useState([])
  const [eps, setEps] = useState(5)
  const [hours, setHours] = useState(24)
  const [error, setError] = useState('')
  const [page, setPage] = useState(0)

  useEffect(() => {
    const load = () => {
      get('/summary').then(setSummary).catch((e) => setError(e.message))
      get(`/events?eps_km=${eps}&window_hours=${hours}`).then((r) => setEvents(r.events))
      get(`/alerts?eps_km=${eps}&window_hours=${hours}`).then((r) => setAlerts(r.alerts))
    }
    load()
    const id = setInterval(load, 60000) // pick up new detections once a minute
    return () => clearInterval(id)
  }, [eps, hours])

  // Drawn in order, so the most severe events end up on top, and small ones on top of large ones.
  const points = useMemo(() => [...events]
    .sort((a, b) => RANK[a.severity] - RANK[b.severity] || b.radius_km - a.radius_km)
    .map((e) => ({
      lat: e.lat, lon: e.lon, color: COLOR[e.severity], km: e.radius_km,
      label: `${e.detections} detections within ${e.radius_km.toFixed(1)} km, ${whole(e.total_frp)} MW, ${e.severity}`,
    })), [events])

  const pages = Math.max(1, Math.ceil(alerts.length / PAGE))
  const shown = Math.min(page, pages - 1) // the list can shrink after a reload
  const rows = alerts.slice(shown * PAGE, (shown + 1) * PAGE)

  return (
    <div className="page">
      <h1>Wildfire Alert Pipeline</h1>
      <p className="sub">Satellite hot-pixel detections grouped into fire events and ranked by intensity.</p>
      {summary?.is_sample && <p className="banner">Invented sample detections, not real fires. Run scripts/fetch_firms.py with a NASA FIRMS key for live data.</p>}
      {error && <p className="error">{error}</p>}
      {summary && (
        <div className="card row">
          <Stat label="Detections" value={summary.detections.toLocaleString()} />
          <Stat label="Fire events" value={whole(events.length)} />
          <Stat label="Alerts" value={whole(alerts.length)} />
          <Stat label="Total radiative power" value={`${whole(summary.total_frp)} MW`} />
          <label>Group detections within <select value={eps} onChange={(e) => setEps(+e.target.value)}>
            {[2, 5, 10, 25].map((k) => <option key={k} value={k}>{k} km</option>)}
          </select> and <select value={hours} onChange={(e) => setHours(+e.target.value)}>
            {[12, 24, 48, 72].map((h) => <option key={h} value={h}>{h} hours</option>)}
          </select></label>
        </div>
      )}
      <MapView points={points} />
      <div className="card">
        <h2>Alerts</h2>
        <table>
          <thead><tr><th>Severity</th><th>Location</th><th className="num">Detections</th><th className="num">Total MW</th><th className="num">Radius</th><th>Last seen</th></tr></thead>
          <tbody>{rows.map((a) => (
            <tr key={a.id}>
              <td><span className={`tag ${a.severity === 'high' ? 'bad' : ''}`}>{a.severity}</span></td>
              <td>{a.lat.toFixed(2)}, {a.lon.toFixed(2)}</td><td className="num">{whole(a.detections)}</td>
              <td className="num">{whole(a.total_frp)}</td><td className="num">{a.radius_km.toFixed(1)} km</td>
              <td>{a.last_seen.replace('T', ' ')}</td>
            </tr>
          ))}</tbody>
        </table>
        {alerts.length > PAGE && (
          <div className="row pager">
            <span>{whole(shown * PAGE + 1)} to {whole(shown * PAGE + rows.length)} of {whole(alerts.length)}</span>
            <button className="ghost" disabled={shown === 0} onClick={() => setPage(shown - 1)}>Previous</button>
            <button className="ghost" disabled={shown >= pages - 1} onClick={() => setPage(shown + 1)}>Next</button>
          </div>
        )}
      </div>
    </div>
  )
}
