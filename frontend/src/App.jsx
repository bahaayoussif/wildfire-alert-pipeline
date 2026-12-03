import React, { useEffect, useState } from 'react'
import { get } from './api'
import { Stat } from './ui'
import MapView from './MapView'

const COLOR = { high: '#c0392b', medium: '#d98a1f', low: '#2f6f4f' }

export default function App() {
  const [summary, setSummary] = useState(null)
  const [events, setEvents] = useState([])
  const [alerts, setAlerts] = useState([])
  const [eps, setEps] = useState(5)
  const [hours, setHours] = useState(24)
  const [error, setError] = useState('')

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

  const points = events.map((e) => ({
    lat: e.lat, lon: e.lon, color: COLOR[e.severity], radius: 6 + Math.sqrt(e.detections) * 2.5,
    label: `${e.detections} detections, ${e.total_frp.toFixed(0)} MW, ${e.severity}`,
  }))

  return (
    <div className="page">
      <h1>Wildfire Alert Pipeline</h1>
      <p className="sub">Satellite hot-pixel detections grouped into fire events and ranked by intensity.</p>
      {summary?.is_sample && <p className="banner">Invented sample detections, not real fires. Run scripts/fetch_firms.py with a NASA FIRMS key for live data.</p>}
      {error && <p className="error">{error}</p>}
      {summary && (
        <div className="card row">
          <Stat label="Detections" value={summary.detections.toLocaleString()} />
          <Stat label="Fire events" value={events.length} />
          <Stat label="Alerts" value={alerts.length} />
          <Stat label="Total radiative power" value={`${summary.total_frp.toFixed(0)} MW`} />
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
          <tbody>{alerts.map((a) => (
            <tr key={a.id}>
              <td><span className={`tag ${a.severity === 'high' ? 'bad' : ''}`}>{a.severity}</span></td>
              <td>{a.lat.toFixed(2)}, {a.lon.toFixed(2)}</td><td className="num">{a.detections}</td>
              <td className="num">{a.total_frp.toFixed(0)}</td><td className="num">{a.radius_km.toFixed(1)} km</td>
              <td>{a.last_seen.replace('T', ' ')}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </div>
  )
}
