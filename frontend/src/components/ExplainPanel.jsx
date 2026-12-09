import React from 'react'
import { Sparkles, X, TrendingUp, TrendingDown } from 'lucide-react'
import StockChart from './StockChart.jsx'

export default function ExplainPanel({
  alert,
  explanation,
  loading,
  error,
  onClose,
}) {
  if (!alert) return null

  return (
    <aside className="explain-panel" aria-label="AI Explanation panel">
      <div className="explain-header">
        <div>
          <h3>
            <Sparkles size={16} color="#0f766e" />
            AI Explanation
          </h3>
          <p className="explain-sub">
            {alert.facility_short_name} · {alert.medicine_name}
          </p>
        </div>
        <button
          type="button"
          className="close-btn"
          onClick={onClose}
          aria-label="Close explanation panel"
        >
          <X size={16} />
        </button>
      </div>

      <div className="explain-body">
        <div className="kpi-strip">
          <div className="kpi-mini">
            <span>Stock</span>
            <strong>{alert.current_stock} {alert.unit}</strong>
          </div>
          <div className="kpi-mini">
            <span>Days Left</span>
            <strong
              style={{
                color:
                  alert.risk === 'critical'
                    ? '#dc2626'
                    : alert.risk === 'warning'
                    ? '#b45309'
                    : '#047857',
              }}
            >
              {alert.days_left}d ({alert.risk})
            </strong>
          </div>
          <div className="kpi-mini">
            <span>14d Trend</span>
            <strong style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
              {alert.trend === 'up' ? (
                <TrendingUp size={14} color="#dc2626" />
              ) : (
                <TrendingDown size={14} color="#047857" />
              )}
              {alert.trend_pct >= 0 ? `+${alert.trend_pct}%` : `${alert.trend_pct}%`}
            </strong>
          </div>
        </div>

        <StockChart alert={alert} />

        {loading && (
          <div className="skeleton-box">Generating plain-language explanation...</div>
        )}

        {error && !loading && (
          <div className="error-banner">{error}</div>
        )}

        {explanation && !loading && (
          <>
            <div className="explain-block">
              <h4>Why it will happen</h4>
              <p>{explanation.why_it_will_happen}</p>
            </div>
            <div className="explain-block">
              <h4>Who is affected</h4>
              <p>{explanation.who_is_affected}</p>
            </div>
            <div className="explain-block">
              <h4>What to do</h4>
              <p>{explanation.what_to_do}</p>
            </div>
            <div className="explain-source">
              <span>
                Source:{' '}
                <strong>
                  {explanation.source === 'gemini'
                    ? 'Gemini API'
                    : 'Deterministic Template Fallback'}
                </strong>
              </span>
              <span>Lead time: {alert.lead_time_days}d</span>
            </div>
          </>
        )}
      </div>
    </aside>
  )
}
