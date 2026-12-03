// Leaflet map that draws circle markers. points: [{ id, lat, lon, color, label, km or radius }]
// view moves the map: { box: [west, south, east, north] } or { id, lat, lon, km } to show one point
// and open its popup. onMove is called with [west, south, east, north] whenever the visible area changes.
// A point with km is drawn at its real size on the ground, but never smaller than MIN_PX,
// so it stays visible when zoomed out. A point with radius keeps that size in pixels.
import React, { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

const MIN_PX = 3
const EQUATOR_M = 40075016.686

export default function MapView({ points, view, onMove, center = [20, 0], zoom = 2 }) {
  const el = useRef(null)
  const map = useRef(null)
  const layer = useRef(null)
  const fitted = useRef(false)
  const moved = useRef(onMove)
  moved.current = onMove

  // Pixel radius of every marker for the current zoom.
  const resize = () => {
    const perMetre = (256 * 2 ** map.current.getZoom()) / EQUATOR_M
    layer.current.eachLayer((m) => {
      const p = m.options.point
      if (p.km == null) return
      m.setRadius(Math.max(MIN_PX, (p.km * 1000 * perMetre) / Math.cos((p.lat * Math.PI) / 180)))
    })
  }

  useEffect(() => {
    map.current = L.map(el.current, { preferCanvas: true }).setView(center, zoom) // canvas copes with many markers
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map.current)
    layer.current = L.layerGroup().addTo(map.current)
    map.current.on('zoomend', resize)
    map.current.on('moveend', () => {
      const b = map.current.getBounds()
      moved.current?.([b.getWest(), b.getSouth(), b.getEast(), b.getNorth()])
    })
    return () => map.current.remove()
  }, [])

  useEffect(() => {
    if (!layer.current) return
    layer.current.clearLayers()
    const latlngs = []
    points.forEach((p) => {
      const m = L.circleMarker([p.lat, p.lon], {
        radius: p.radius || 6, color: p.color || '#2f6f4f', weight: 1, fillOpacity: 0.55, point: p,
      })
      if (p.label) m.bindPopup(p.label)
      m.addTo(layer.current)
      latlngs.push([p.lat, p.lon])
    })
    // Fit once, on the first data. Later reloads keep wherever the user has moved the map.
    if (latlngs.length && !fitted.current) {
      fitted.current = true
      map.current.fitBounds(latlngs, { padding: [30, 30], maxZoom: 14 })
    }
    resize()
  }, [points])

  useEffect(() => {
    if (!view || !map.current) return
    if (view.box) {
      const [west, south, east, north] = view.box
      map.current.fitBounds([[south, west], [north, east]])
      return
    }
    // at least 20 km across, so a small event is shown with some surroundings
    map.current.fitBounds(L.latLng(view.lat, view.lon).toBounds(Math.max(20000, view.km * 3000)))
    layer.current.eachLayer((m) => { if (m.options.point.id === view.id) m.openPopup() })
    el.current.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [view])

  return <div className="map" ref={el} />
}
