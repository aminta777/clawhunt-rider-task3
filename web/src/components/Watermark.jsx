import { useEffect, useState } from 'react'
import { api } from '../api'

// Personal watermark overlay: 姓名 · 工号 · 日期, tiled diagonally across
// the whole page. Data comes from GET /api/v1/me/watermark (task 5 owns
// the real identity in full delivery; the MVP serves demo values).
export default function Watermark() {
  const [wm, setWm] = useState(null)

  useEffect(() => {
    api.watermark().then(setWm).catch(() => setWm(null))
  }, [])

  if (!wm) return null
  const text = `${wm.name} · ${wm.employee_no} · ${wm.date}`
  const tiles = Array.from({ length: 24 }, (_, i) => i)

  return (
    <div
      aria-hidden
      style={{
        position: 'fixed', inset: 0, zIndex: 2000, pointerEvents: 'none',
        overflow: 'hidden',
      }}
    >
      <div
        style={{
          position: 'absolute', inset: -200,
          display: 'flex', flexWrap: 'wrap', alignContent: 'space-around',
          justifyContent: 'space-around', transform: 'rotate(-18deg)',
        }}
      >
        {tiles.map((i) => (
          <span
            key={i}
            style={{
              color: 'rgba(0, 0, 0, 0.07)', fontSize: 15, fontWeight: 600,
              whiteSpace: 'nowrap', margin: 60, userSelect: 'none',
            }}
          >
            {text}
          </span>
        ))}
      </div>
    </div>
  )
}
