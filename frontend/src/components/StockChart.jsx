import React from 'react'

/**
 * Compact dual-chart SVG for the selected alert:
 * 1) Last 14/30d daily consumption bars with 14-day average line
 * 2) Projected stock run-out curve (with optional incoming transfer line)
 */
export default function StockChart({ alert }) {
  const history = (alert.history_30d || []).slice(-14)
  const projection = alert.projected_runout || []

  // Chart 1: 14-day consumption bars
  const w = 340
  const h1 = 92
  const padL = 26
  const padR = 8
  const padT = 10
  const padB = 20

  const maxCons = Math.max(
    1,
    alert.avg_daily_use * 1.4,
    ...history.map((d) => d.qty),
  )
  const barStep = history.length > 0 ? (w - padL - padR) / history.length : 18
  const barW = Math.max(6, barStep - 4)
  const yCons = (v) => padT + (1 - v / maxCons) * (h1 - padT - padB)
  const avgY = yCons(alert.avg_daily_use)

  // Chart 2: Projected run-out
  const h2 = 108
  const maxDay = Math.max(1, ...projection.map((p) => p.day))
  const maxStock = Math.max(
    1,
    alert.current_stock + (alert.incoming_transfer_qty || 0),
    alert.safety_stock || 0,
  )
  const xProj = (day) => padL + (day / maxDay) * (w - padL - padR)
  const yProj = (val) => padT + (1 - val / maxStock) * (h2 - padT - padB)

  const basePath = projection
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${xProj(p.day).toFixed(1)} ${yProj(p.stock).toFixed(1)}`)
    .join(' ')

  const hasTransfer =
    alert.incoming_transfer_qty > 0 &&
    projection.some((p) => p.stock_with_transfer !== null)

  const transferPath = hasTransfer
    ? projection
        .map(
          (p, i) =>
            `${i === 0 ? 'M' : 'L'} ${xProj(p.day).toFixed(1)} ${yProj(
              p.stock_with_transfer ?? p.stock,
            ).toFixed(1)}`,
        )
        .join(' ')
    : ''

  const runoutPoint = projection.find((p) => p.stock <= 0)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
      <div className="chart-box">
        <div className="chart-title">
          <span>14-Day Daily Consumption</span>
          <span>Avg: {alert.avg_daily_use} {alert.unit}/day</span>
        </div>
        <svg viewBox={`0 0 ${w} ${h1}`} width="100%" aria-label="14 day consumption chart">
          <line x1={padL} y1={h1 - padB} x2={w - padR} y2={h1 - padB} stroke="#cbd5e1" strokeWidth="1" />
          <text x={2} y={padT + 6} fontSize="9" fill="#64748b">
            {Math.ceil(maxCons)}
          </text>
          <text x={10} y={h1 - padB} fontSize="9" fill="#64748b">
            0
          </text>
          {history.map((d, idx) => {
            const x = padL + idx * barStep + 2
            const y = yCons(d.qty)
            const bh = Math.max(1, h1 - padB - y)
            return (
              <rect
                key={d.date}
                x={x}
                y={y}
                width={barW}
                height={bh}
                rx="2"
                fill="#0ea5e9"
                opacity="0.82"
              >
                <title>{`${d.date}: ${d.qty} ${alert.unit}`}</title>
              </rect>
            )
          })}
          <line
            x1={padL}
            y1={avgY}
            x2={w - padR}
            y2={avgY}
            stroke="#0f766e"
            strokeWidth="1.5"
            strokeDasharray="4 3"
          />
          {history.length > 0 && (
            <>
              <text x={padL} y={h1 - 5} fontSize="9" fill="#64748b">
                {history[0].date.slice(5)}
              </text>
              <text x={w - padR - 28} y={h1 - 5} fontSize="9" fill="#64748b">
                {history[history.length - 1].date.slice(5)}
              </text>
            </>
          )}
        </svg>
      </div>

      <div className="chart-box">
        <div className="chart-title">
          <span>Projected Stock Run-Out</span>
          <span>
            {runoutPoint ? `Hits 0 in ~${alert.days_left}d` : `${alert.days_left}d cover`}
          </span>
        </div>
        <svg viewBox={`0 0 ${w} ${h2}`} width="100%" aria-label="Projected stock runout chart">
          <line x1={padL} y1={h2 - padB} x2={w - padR} y2={h2 - padB} stroke="#cbd5e1" strokeWidth="1" />
          <line x1={padL} y1={padT} x2={padL} y2={h2 - padB} stroke="#cbd5e1" strokeWidth="1" />

          {/* Safety stock reference line */}
          {alert.safety_stock <= maxStock && (
            <line
              x1={padL}
              y1={yProj(alert.safety_stock)}
              x2={w - padR}
              y2={yProj(alert.safety_stock)}
              stroke="#d97706"
              strokeWidth="1"
              strokeDasharray="3 3"
            />
          )}

          {hasTransfer && (
            <path
              d={transferPath}
              fill="none"
              stroke="#059669"
              strokeWidth="2"
              strokeDasharray="5 3"
            />
          )}

          <path
            d={basePath}
            fill="none"
            stroke={alert.risk === 'critical' ? '#dc2626' : alert.risk === 'warning' ? '#d97706' : '#0284c7'}
            strokeWidth="2.3"
          />

          <text x={2} y={padT + 6} fontSize="9" fill="#64748b">
            {Math.ceil(maxStock)}
          </text>
          <text x={10} y={h2 - padB} fontSize="9" fill="#64748b">
            0
          </text>
          <text x={padL} y={h2 - 5} fontSize="9" fill="#64748b">
            Today
          </text>
          <text x={w - padR - 24} y={h2 - 5} fontSize="9" fill="#64748b">
            +{maxDay}d
          </text>
        </svg>
        <div className="chart-legend">
          <span className="legend-item">
            <span
              className="legend-swatch"
              style={{
                background:
                  alert.risk === 'critical' ? '#dc2626' : alert.risk === 'warning' ? '#d97706' : '#0284c7',
              }}
            />
            Current trajectory
          </span>
          <span className="legend-item">
            <span className="legend-swatch" style={{ background: '#d97706' }} />
            Safety target ({alert.safety_stock})
          </span>
          {hasTransfer && (
            <span className="legend-item">
              <span className="legend-swatch" style={{ background: '#059669' }} />
              With +{alert.incoming_transfer_qty} transfer
            </span>
          )}
        </div>
      </div>
    </div>
  )
}
