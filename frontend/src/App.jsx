import React, { useEffect, useMemo, useState } from 'react'
import { get } from './api'
import { Stat } from './ui'
import MapView from './MapView'

const COLOR = { high: '#c0392b', medium: '#d98a1f', low: '#2f6f4f' }
const RANK = { low: 0, medium: 1, high: 2 }
const PAGE = 50 // alert rows per page
const whole = (n) => n.toLocaleString(undefined, { maximumFractionDigits: 0 })
const time = (iso) => Date.parse(iso + 'Z') // API times are UTC without a zone suffix
// What the rank can be based on. Rank 1 is the largest value among the alerts that pass the filters.
const RANK_BY = [
  { key: 'total_frp', label: 'total power' },
  { key: 'detections', label: 'detections' },
  { key: 'radius_km', label: 'radius' },
  { key: 'last_seen', label: 'most recent' },
]
const WORLD = [-170, -56, 180, 75] // [west, south, east, north]
// The box around a set of events, for moving the map to a region or country.
const boxAround = (list) => list.length ? [Math.min(...list.map((e) => e.lon)) - 1, Math.min(...list.map((e) => e.lat)) - 1,
  Math.max(...list.map((e) => e.lon)) + 1, Math.max(...list.map((e) => e.lat)) + 1] : WORLD
const inside = (e, [west, south, east, north]) => e.lat >= south && e.lat <= north &&
  (east - west >= 360 || [0, 360, -360].some((turn) => e.lon + turn >= west && e.lon + turn <= east)) // the map can be panned past 180
// Sortable table columns.
const COLUMNS = [
  { key: 'rank', label: 'Rank', num: true, value: (a) => a.place, first: 'asc' },
  { key: 'severity', label: 'Severity', value: (a) => RANK[a.severity] },
  { key: 'country', label: 'Country' },
  { key: 'location', label: 'Location' },
  { key: 'detections', label: 'Detections', num: true, value: (a) => a.detections },
  { key: 'total_frp', label: 'Total MW', num: true, value: (a) => a.total_frp },
  { key: 'radius_km', label: 'Radius', num: true, value: (a) => a.radius_km },
  { key: 'last_seen', label: 'Last seen', value: (a) => time(a.last_seen) },
]

export default function App() {
  const [summary, setSummary] = useState(null)
  const [events, setEvents] = useState([])
  const [alerts, setAlerts] = useState([])
  const [eps, setEps] = useState(5)
  const [hours, setHours] = useState(24)
  const [error, setError] = useState('')
  const [page, setPage] = useState(0)
  const [severity, setSeverity] = useState('low') // lowest severity shown
  const [recent, setRecent] = useState(0) // hours before the latest detection, 0 for any time
  const [minDetections, setMinDetections] = useState(0)
  const [sort, setSort] = useState({ key: 'rank', dir: 'asc' })
  const [rankBy, setRankBy] = useState('total_frp')
  const [region, setRegion] = useState('') // '' for the whole world, 'view' for the visible map, or a continent
  const [country, setCountry] = useState('') // '' for any country
  const [bounds, setBounds] = useState(WORLD) // visible map area
  const [view, setView] = useState(null)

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

  // The filters apply to the map and to the table alike.
  const latest = summary ? time(summary.to) : 0
  const keep = (e) => RANK[e.severity] >= RANK[severity] && e.detections >= minDetections &&
    (!recent || time(e.last_seen) >= latest - recent * 3600000) &&
    (!region || region === 'view' || e.continent === region) && (!country || e.country === country)
  const visible = useMemo(() => events.filter(keep), [events, severity, recent, minDetections, latest, region, country])
  // Continents and countries that have events, from the country borders the backend checks each event against.
  const regions = useMemo(() => [...new Set(events.map((e) => e.continent).filter(Boolean))].sort(), [events])
  const countries = useMemo(() => [...new Set(events.filter((e) => e.country && (!region || region === 'view' || e.continent === region))
    .map((e) => e.country))].sort(), [events, region])
  // "Visible map" narrows the table only: the map already shows just that area.
  const area = region === 'view' ? bounds : null
  const ranked = useMemo(() => {
    const value = COLUMNS.find((c) => c.key === rankBy).value
    return alerts.filter((a) => keep(a) && (!area || inside(a, area)))
      .sort((a, b) => value(b) - value(a) || a.rank - b.rank).map((a, i) => ({ ...a, place: i + 1 }))
  }, [alerts, severity, recent, minDetections, latest, region, country, area, rankBy])
  const listed = useMemo(() => {
    const value = COLUMNS.find((c) => c.key === sort.key).value
    const sign = sort.dir === 'asc' ? 1 : -1
    return [...ranked].sort((a, b) => sign * (value(a) - value(b)) || a.place - b.place)
  }, [ranked, sort])
  const rankLabel = RANK_BY.find((r) => r.key === rankBy).label
  const pickRegion = (e) => {
    const name = e.target.value
    setRegion(name); setCountry(''); setPage(0)
    if (name !== 'view') setView({ box: name ? boxAround(events.filter((x) => x.continent === name)) : WORLD })
  }
  const pickCountry = (e) => {
    const name = e.target.value
    setCountry(name); setPage(0)
    if (name) setView({ box: boxAround(events.filter((x) => x.country === name)) })
  }
  const pickRank = (e) => { setRankBy(e.target.value); setSort({ key: 'rank', dir: 'asc' }); setPage(0) }
  const filter = (set) => (e) => { set(e.target.value === '' || isNaN(+e.target.value) ? e.target.value : +e.target.value); setPage(0) }
  const sortBy = (c) => {
    setSort(sort.key === c.key ? { key: c.key, dir: sort.dir === 'asc' ? 'desc' : 'asc' } : { key: c.key, dir: c.first || 'desc' })
    setPage(0)
  }

  // Drawn in order, so the most severe events end up on top, and small ones on top of large ones.
  const points = useMemo(() => [...visible]
    .sort((a, b) => RANK[a.severity] - RANK[b.severity] || b.radius_km - a.radius_km)
    .map((e) => ({
      id: e.id, lat: e.lat, lon: e.lon, color: COLOR[e.severity], km: e.radius_km,
      label: `${e.country || 'At sea'}: ${e.detections} detections within ${e.radius_km.toFixed(1)} km, ${whole(e.total_frp)} MW, ${e.severity}, last seen ${e.last_seen.replace('T', ' ')}`,
    })), [visible])

  const pages = Math.max(1, Math.ceil(listed.length / PAGE))
  const shown = Math.min(page, pages - 1) // the list can shrink after a reload
  const rows = listed.slice(shown * PAGE, (shown + 1) * PAGE)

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
      <div className="card row filters">
        <label>Region <select value={region} onChange={pickRegion}>
          <option value="">whole world</option>
          {regions.map((r) => <option key={r} value={r}>{r}</option>)}
          <option value="view">visible map area</option>
        </select></label>
        <label>Country <select value={country} onChange={pickCountry}>
          <option value="">any country</option>
          {countries.map((c) => <option key={c} value={c}>{c}</option>)}
        </select></label>
        <label>Show <select value={severity} onChange={filter(setSeverity)}>
          <option value="low">any severity</option><option value="medium">medium and high</option><option value="high">high only</option>
        </select></label>
        <label>last seen <select value={recent} onChange={filter(setRecent)}>
          <option value={0}>at any time</option>
          {[6, 12, 24, 48].map((h) => <option key={h} value={h}>in the latest {h} hours of data</option>)}
        </select></label>
        <label>with at least <input type="number" min="0" value={minDetections || ''} placeholder="any"
          onChange={(e) => { setMinDetections(Math.max(0, +e.target.value || 0)); setPage(0) }} /> detections</label>
        <span>{whole(visible.length)} of {whole(events.length)} events on the map, {whole(listed.length)} of {whole(alerts.length)} alerts in the table</span>
      </div>
      <MapView points={points} view={view} onMove={setBounds} />
      <div className="card">
        <div className="row head">
          <h2>Alerts</h2>
          <label className="filters">Rank by <select value={rankBy} onChange={pickRank}>
            {RANK_BY.map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}
          </select></label>
        </div>
        <p className="sub filters">Rank 1 is the top alert by {rankLabel} among those listed. Click a heading to reorder, or a row to see the event on the map.</p>
        <table>
          <thead><tr>{COLUMNS.map((c) => !c.value ? <th key={c.key}>{c.label}</th> : (
            <th key={c.key} className={`sort ${c.num ? 'num' : ''} ${sort.key === c.key ? 'on' : ''}`} onClick={() => sortBy(c)}>
              {c.label}{sort.key === c.key ? (sort.dir === 'asc' ? ' ▲' : ' ▼') : ''}
            </th>
          ))}</tr></thead>
          <tbody>{rows.map((a) => (
            <tr key={a.id} onClick={() => setView({ id: a.id, lat: a.lat, lon: a.lon, km: a.radius_km })}>
              <td className="num">{whole(a.place)}</td>
              <td><span className={`tag ${a.severity === 'high' ? 'bad' : ''}`}>{a.severity}</span></td>
              <td>{a.country || 'At sea'}</td>
              <td>{a.lat.toFixed(2)}, {a.lon.toFixed(2)}</td>
              <td className={`num ${rankBy === 'detections' ? 'on' : ''}`}>{whole(a.detections)}</td>
              <td className={`num ${rankBy === 'total_frp' ? 'on' : ''}`}>{whole(a.total_frp)}</td>
              <td className={`num ${rankBy === 'radius_km' ? 'on' : ''}`}>{a.radius_km.toFixed(1)} km</td>
              <td className={rankBy === 'last_seen' ? 'on' : ''}>{a.last_seen.replace('T', ' ')}</td>
            </tr>
          ))}</tbody>
        </table>
        {!listed.length && <p className="sub">No alerts match the filters.</p>}
        {listed.length > PAGE && (
          <div className="row pager">
            <span>{whole(shown * PAGE + 1)} to {whole(shown * PAGE + rows.length)} of {whole(listed.length)}</span>
            <button className="ghost" disabled={shown === 0} onClick={() => setPage(shown - 1)}>Previous</button>
            <button className="ghost" disabled={shown >= pages - 1} onClick={() => setPage(shown + 1)}>Next</button>
          </div>
        )}
      </div>
    </div>
  )
}
