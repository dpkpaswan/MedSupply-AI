import React, { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Check,
  Clock,
  Package,
  RefreshCw,
  ShoppingCart,
  TrendingDown,
  TrendingUp,
  Truck,
  X,
} from 'lucide-react'
import ExplainPanel from './components/ExplainPanel.jsx'

async function fetchJson(url, options = {}) {
  const res = await fetch(url, options)
  if (!res.ok) {
    const body = await res.text()
    throw new Error(body || `Request failed with ${res.status}`)
  }
  return res.json()
}

export default function App() {
  const [summary, setSummary] = useState(null)
  const [alerts, setAlerts] = useState([])
  const [expiry, setExpiry] = useState([])
  const [transfers, setTransfers] = useState([])
  const [procurement, setProcurement] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [riskFilter, setRiskFilter] = useState('all')
  const [selectedAlertId, setSelectedAlertId] = useState(null)
  const [explanation, setExplanation] = useState(null)
  const [explainLoading, setExplainLoading] = useState(false)
  const [explainError, setExplainError] = useState('')
  const [busyTransferId, setBusyTransferId] = useState(null)

  const loadDashboard = useCallback(async () => {
    try {
      setError('')
      const [sumData, alertsData, expiryData, transfersData, procData] =
        await Promise.all([
          fetchJson('/api/summary'),
          fetchJson('/api/alerts'),
          fetchJson('/api/expiry'),
          fetchJson('/api/transfers'),
          fetchJson('/api/procurement'),
        ])
      setSummary(sumData)
      setAlerts(alertsData)
      setExpiry(expiryData)
      setTransfers(transfersData)
      setProcurement(procData)
    } catch (err) {
      setError(err.message || 'Failed to load MedSupply AI dashboard data.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadDashboard()
  }, [loadDashboard])

  const loadExplanation = useCallback(async (alertId) => {
    if (!alertId) return
    setExplainLoading(true)
    setExplainError('')
    try {
      const data = await fetchJson(`/api/explain/${encodeURIComponent(alertId)}`)
      setExplanation(data)
    } catch (err) {
      setExplainError(err.message || 'Unable to generate explanation.')
    } finally {
      setExplainLoading(false)
    }
  }, [])

  const handleSelectAlert = (alertId) => {
    setSelectedAlertId(alertId)
    setExplanation(null)
    loadExplanation(alertId)
  }

  const handleTransferAction = async (transferId, action) => {
    setBusyTransferId(transferId)
    try {
      await fetchJson(`/api/transfers/${encodeURIComponent(transferId)}/${action}`, {
        method: 'POST',
      })
      await loadDashboard()
      if (selectedAlertId) {
        loadExplanation(selectedAlertId)
      }
    } catch (err) {
      setError(err.message || `Failed to ${action} transfer ${transferId}.`)
    } finally {
      setBusyTransferId(null)
    }
  }

  const filteredAlerts = useMemo(() => {
    if (riskFilter === 'at_risk') {
      return alerts.filter((a) => a.risk === 'critical' || a.risk === 'warning')
    }
    if (riskFilter === 'critical') {
      return alerts.filter((a) => a.risk === 'critical')
    }
    if (riskFilter === 'warning') {
      return alerts.filter((a) => a.risk === 'warning')
    }
    return alerts
  }, [alerts, riskFilter])

  const selectedAlert = useMemo(
    () => alerts.find((a) => a.alert_id === selectedAlertId) || null,
    [alerts, selectedAlertId],
  )

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <div className="brand-icon" aria-hidden="true">
              <Activity size={20} />
            </div>
            <div>
              <h1>MedSupply AI</h1>
              <p>Healthcare Medicine Supply Intelligence · Predict, Redistribute, Procure</p>
            </div>
          </div>

          <div className="topbar-meta">
            {summary && (
              <span className="meta-pill">
                <Clock size={13} />
                Snapshot: {summary.reference_date}
              </span>
            )}
            <span className="meta-pill">
              <span className="status-dot" />
              Deterministic Engine + Gemini Explainer
            </span>
            <button
              type="button"
              className="filter-btn"
              onClick={loadDashboard}
              title="Refresh data"
            >
              <RefreshCw size={12} style={{ marginRight: 4, verticalAlign: 'middle' }} />
              Refresh
            </button>
          </div>
        </div>
      </header>

      <main className="main-container">
        {error && <div className="error-banner">{error}</div>}

        {/* Top: 4 Summary Cards */}
        <section className="summary-grid" aria-label="Supply summary">
          <div className="summary-card critical">
            <div className="summary-top">
              <span>Critical Shortages</span>
              <AlertTriangle size={16} color="#dc2626" />
            </div>
            <div className="summary-value">
              {loading ? '—' : summary?.critical_shortages ?? 0}
            </div>
            <div className="summary-sub">
              {summary ? `+ ${summary.warning_shortages} warning alerts (<=10d)` : 'Loading...'}
            </div>
          </div>

          <div className="summary-card expiring">
            <div className="summary-top">
              <span>Expiring Stock</span>
              <Package size={16} color="#b45309" />
            </div>
            <div className="summary-value">
              {loading ? '—' : summary?.expiring_batches ?? 0}
            </div>
            <div className="summary-sub">
              {summary
                ? `${summary.expiring_units} units at waste risk`
                : 'Loading...'}
            </div>
          </div>

          <div className="summary-card transfers">
            <div className="summary-top">
              <span>Pending Transfers</span>
              <Truck size={16} color="#0f766e" />
            </div>
            <div className="summary-value">
              {loading ? '—' : summary?.pending_transfers ?? 0}
            </div>
            <div className="summary-sub">
              {summary
                ? `${summary.approved_transfers} approved · ${summary.rejected_transfers} rejected`
                : 'Loading...'}
            </div>
          </div>

          <div className="summary-card orders">
            <div className="summary-top">
              <span>Procurement Orders</span>
              <ShoppingCart size={16} color="#1d4ed8" />
            </div>
            <div className="summary-value">
              {loading ? '—' : summary?.procurement_orders ?? 0}
            </div>
            <div className="summary-sub">
              {summary
                ? `${summary.procurement_total_units} total units to order`
                : 'Loading...'}
            </div>
          </div>
        </section>

        <div className={`content-layout ${selectedAlert ? 'with-panel' : ''}`}>
          <div className="sections-column">
            {/* Section 1: Alerts list sorted by days left */}
            <section className="section-card" aria-label="Shortage alerts">
              <div className="section-header">
                <div>
                  <div className="section-title-group">
                    <h2>1. Stockout Risk Alerts</h2>
                  </div>
                  <p className="section-subtitle">
                    Sorted by days of cover remaining (14-day average burn). Click any alert for chart &amp; AI explanation.
                  </p>
                </div>

                <div className="filter-pills">
                  <button
                    type="button"
                    className={`filter-btn ${riskFilter === 'all' ? 'active' : ''}`}
                    onClick={() => setRiskFilter('all')}
                  >
                    All ({alerts.length})
                  </button>
                  <button
                    type="button"
                    className={`filter-btn ${riskFilter === 'at_risk' ? 'active' : ''}`}
                    onClick={() => setRiskFilter('at_risk')}
                  >
                    At Risk ({(summary?.critical_shortages ?? 0) + (summary?.warning_shortages ?? 0)})
                  </button>
                  <button
                    type="button"
                    className={`filter-btn ${riskFilter === 'critical' ? 'active' : ''}`}
                    onClick={() => setRiskFilter('critical')}
                  >
                    Critical ({summary?.critical_shortages ?? 0})
                  </button>
                  <button
                    type="button"
                    className={`filter-btn ${riskFilter === 'warning' ? 'active' : ''}`}
                    onClick={() => setRiskFilter('warning')}
                  >
                    Warning ({summary?.warning_shortages ?? 0})
                  </button>
                </div>
              </div>

              <div className="alerts-scroll">
                {loading ? (
                  <div className="empty-state">Loading facility stock alerts...</div>
                ) : filteredAlerts.length === 0 ? (
                  <div className="empty-state">No alerts match this filter.</div>
                ) : (
                  filteredAlerts.map((alert) => {
                    const isSelected = alert.alert_id === selectedAlertId
                    return (
                      <button
                        key={alert.alert_id}
                        type="button"
                        className={`alert-row risk-${alert.risk} ${isSelected ? 'selected' : ''}`}
                        onClick={() => handleSelectAlert(alert.alert_id)}
                      >
                        <div>
                          <span className={`badge badge-${alert.risk}`}>
                            {alert.risk}
                          </span>
                        </div>

                        <div>
                          <div className="cell-primary">
                            {alert.medicine_name}
                            {(alert.medicine_alias === 'Medicine X' ||
                              alert.medicine_alias === 'Medicine Y') && (
                              <span className="alias-tag">{alert.medicine_alias}</span>
                            )}
                          </div>
                          <div className="cell-sub">
                            {alert.facility_short_name} · {alert.category}
                            {alert.approved_transfer_qty > 0 && (
                              <span style={{ color: '#047857', fontWeight: 600 }}>
                                {' '}· +{alert.approved_transfer_qty} approved transfer
                              </span>
                            )}
                            {alert.pending_transfer_qty > 0 && alert.approved_transfer_qty === 0 && (
                              <span style={{ color: '#0f766e', fontWeight: 600 }}>
                                {' '}· +{alert.pending_transfer_qty} transfer proposed
                              </span>
                            )}
                          </div>
                        </div>

                        <div>
                          <div className="cell-primary">
                            {alert.current_stock} {alert.unit}
                          </div>
                          <div className="cell-sub">
                            {alert.avg_daily_use}/day burn
                          </div>
                        </div>

                        <div>
                          <span className={`trend-pill trend-${alert.trend}`}>
                            {alert.trend === 'up' ? (
                              <TrendingUp size={13} />
                            ) : (
                              <TrendingDown size={13} />
                            )}
                            {alert.trend}
                          </span>
                          <div className="cell-sub">
                            {alert.trend_pct >= 0 ? `+${alert.trend_pct}%` : `${alert.trend_pct}%`}
                          </div>
                        </div>

                        <div
                          className="days-cell"
                          style={{
                            color:
                              alert.risk === 'critical'
                                ? '#dc2626'
                                : alert.risk === 'warning'
                                ? '#b45309'
                                : '#047857',
                          }}
                        >
                          {alert.days_left}d
                          <div className="cell-sub" style={{ fontWeight: 400 }}>
                            lead {alert.lead_time_days}d
                          </div>
                        </div>

                        <div className="explain-cue">
                          {isSelected ? 'Viewing' : 'Explain →'}
                        </div>
                      </button>
                    )
                  })
                )}
              </div>
            </section>

            {/* Section 2: Transfer Proposals */}
            <section className="section-card" aria-label="Transfer proposals">
              <div className="section-header">
                <div>
                  <div className="section-title-group">
                    <h2>2. Redistribution Transfer Proposals</h2>
                  </div>
                  <p className="section-subtitle">
                    Matches at-risk facilities with nearest surplus donors (keeping sender safety stock + 14-day post-arrival expiry buffer).
                  </p>
                </div>
                <span className="badge badge-info">
                  For authorised personnel
                </span>
              </div>

              {loading ? (
                <div className="empty-state">Calculating redistribution plan...</div>
              ) : transfers.length === 0 ? (
                <div className="empty-state">No redistribution transfers needed.</div>
              ) : (
                <div className="transfers-grid">
                  {transfers.map((trf) => {
                    const decided = trf.status !== 'pending'
                    const isBusy = busyTransferId === trf.id
                    return (
                      <article
                        key={trf.id}
                        className={`transfer-card ${trf.status}`}
                      >
                        <div>
                          <div className="transfer-top">
                            <span className="transfer-id">{trf.id}</span>
                            <span
                              className={`badge ${
                                trf.status === 'approved'
                                  ? 'badge-ok'
                                  : trf.status === 'rejected'
                                  ? 'badge-critical'
                                  : 'badge-warning'
                              }`}
                            >
                              {trf.status}
                            </span>
                          </div>

                          <div className="transfer-route" style={{ marginTop: 8 }}>
                            <span>{trf.from_short_name}</span>
                            <ArrowRight size={15} color="#0f766e" />
                            <span>{trf.to_short_name}</span>
                          </div>

                          <div className="transfer-qty" style={{ marginTop: 4 }}>
                            {trf.qty} {trf.unit} · {trf.medicine_name}
                          </div>

                          <div className="transfer-meta" style={{ marginTop: 6 }}>
                            <span>{trf.distance_km} km</span>
                            <span>·</span>
                            <span>{trf.transit_days}d transit</span>
                            <span>·</span>
                            <span>
                              Batch exp:{' '}
                              {trf.batches_used
                                .map((b) => `${b.days_to_expiry}d`)
                                .join(', ')}
                            </span>
                          </div>

                          <p className="transfer-reason" style={{ marginTop: 8 }}>
                            {trf.reason}
                          </p>
                        </div>

                        <div className="transfer-footer">
                          <span className="auth-label">For authorised personnel</span>
                          <div className="btn-group">
                            <button
                              type="button"
                              className="btn btn-approve"
                              disabled={decided || isBusy}
                              onClick={() => handleTransferAction(trf.id, 'approve')}
                            >
                              <Check size={14} />
                              {trf.status === 'approved' ? 'Approved' : 'Approve'}
                            </button>
                            <button
                              type="button"
                              className="btn btn-reject"
                              disabled={decided || isBusy}
                              onClick={() => handleTransferAction(trf.id, 'reject')}
                            >
                              <X size={14} />
                              {trf.status === 'rejected' ? 'Rejected' : 'Reject'}
                            </button>
                          </div>
                        </div>
                      </article>
                    )
                  })}
                </div>
              )}
            </section>

            {/* Section 3: Expiry Table */}
            <section className="section-card" aria-label="Expiry waste risk">
              <div className="section-header">
                <div>
                  <div className="section-title-group">
                    <h2>3. Expiry &amp; Spoilage Risk</h2>
                  </div>
                  <p className="section-subtitle">
                    Batches where stock exceeds projected usage before expiry: qty − (avg use × days to expiry) &gt; 0.
                  </p>
                </div>
              </div>

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Facility</th>
                      <th>Medicine &amp; Batch</th>
                      <th>Batch Qty</th>
                      <th>Days to Expiry</th>
                      <th>Unusable Units</th>
                      <th>Transfer Eligibility</th>
                    </tr>
                  </thead>
                  <tbody>
                    {expiry.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="empty-state">
                          No expiring waste risks detected.
                        </td>
                      </tr>
                    ) : (
                      expiry.map((item) => (
                        <tr
                          key={item.batch_id}
                          className={item.days_to_expiry < 10 ? 'urgent-row' : ''}
                        >
                          <td>
                            <strong>{item.facility_short_name}</strong>
                          </td>
                          <td>
                            <div>{item.medicine_name}</div>
                            <div className="cell-sub">{item.batch_id}</div>
                          </td>
                          <td>
                            {item.qty} {item.unit}
                          </td>
                          <td>
                            <span
                              className={`badge ${
                                item.days_to_expiry < 10
                                  ? 'badge-critical'
                                  : item.days_to_expiry <= 30
                                  ? 'badge-warning'
                                  : 'badge-neutral'
                              }`}
                            >
                              {item.days_to_expiry}d ({item.expiry_date})
                            </span>
                          </td>
                          <td>
                            <strong style={{ color: '#b45309' }}>
                              {item.unusable_units} {item.unit}
                            </strong>
                            <div className="cell-sub">at {item.avg_daily_use}/day</div>
                          </td>
                          <td>
                            {item.can_redistribute ? (
                              <span className="badge badge-ok">
                                Eligible (&ge;14d post-arrival)
                              </span>
                            ) : (
                              <span className="badge badge-critical">
                                Blocked (&lt;14d post-arrival)
                              </span>
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </section>

            {/* Section 4: Procurement Table */}
            <section className="section-card" aria-label="Procurement plan">
              <div className="section-header">
                <div>
                  <div className="section-title-group">
                    <h2>4. Supplier Procurement Plan</h2>
                  </div>
                  <p className="section-subtitle">
                    Order qty = (avg use × (lead time + 7 safety days)) − current stock − incoming transfers. Updates live when transfers are rejected.
                  </p>
                </div>
              </div>

              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Facility</th>
                      <th>Medicine</th>
                      <th>Stock / Target</th>
                      <th>Incoming Transfers</th>
                      <th>Order Qty</th>
                      <th>Order-By Date</th>
                    </tr>
                  </thead>
                  <tbody>
                    {procurement.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="empty-state">
                          All facilities meet safety targets.
                        </td>
                      </tr>
                    ) : (
                      procurement.map((ord) => (
                        <tr
                          key={`${ord.facility_id}-${ord.medicine_id}`}
                          className={ord.urgency === 'immediate' ? 'urgent-row' : ''}
                        >
                          <td>
                            <strong>{ord.facility_short_name}</strong>
                          </td>
                          <td>
                            <div>{ord.medicine_name}</div>
                            <div className="cell-sub">
                              Lead time: {ord.lead_time_days}d · {ord.avg_daily_use}/day
                            </div>
                          </td>
                          <td>
                            {ord.current_stock} / {ord.target_safety_stock} {ord.unit}
                          </td>
                          <td>{ord.incoming_transfers} {ord.unit}</td>
                          <td>
                            <strong style={{ color: '#1d4ed8' }}>
                              {ord.order_qty} {ord.unit}
                            </strong>
                          </td>
                          <td>
                            <span
                              className={`badge ${
                                ord.urgency === 'immediate'
                                  ? 'badge-critical'
                                  : ord.urgency === 'soon'
                                  ? 'badge-warning'
                                  : 'badge-info'
                              }`}
                            >
                              {ord.order_by_date} · {ord.urgency}
                            </span>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          </div>

          {selectedAlert && (
            <ExplainPanel
              alert={selectedAlert}
              explanation={explanation}
              loading={explainLoading}
              error={explainError}
              onClose={() => {
                setSelectedAlertId(null)
                setExplanation(null)
              }}
            />
          )}
        </div>
      </main>
    </div>
  )
}
