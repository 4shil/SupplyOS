import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  Box,
  Check,
  ChevronDown,
  ChevronUp,
  IndianRupee,
  Play,
  Plus,
  ShieldCheck,
  ShoppingCart,
  Sparkles,
  Wallet,
  Workflow,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import type { ActionableRecommendation, DashboardOverview, UpcomingDelivery } from '../api/types';
import { useSupplyStore } from '../store/supplyStore';

const OBJECTIVE_LABELS: Record<string, string> = {
  prevent_stockouts: 'Prevent Stockouts First',
  balanced: 'Balance Stock & Cash',
  conserve_cash: 'Protect Cash & Cut Overstock',
};

export function OverviewPage() {
  const {
    dataVersion,
    bumpDataVersion,
    openQuickStock,
    openQuickOrder,
    setActiveTab,
    setActiveWarehouseId,
    setSelected,
    setWarehouseFocusProductId,
  } = useSupplyStore();

  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedWhy, setExpandedWhy] = useState<Record<number, boolean>>({});
  const [confirmDelivery, setConfirmDelivery] = useState<UpcomingDelivery | null>(null);
  const [runningAutopilot, setRunningAutopilot] = useState(false);
  const [notice, setNotice] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getDashboard()
      .then((res) => {
        if (!cancelled) {
          setData(res);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Unable to load daily briefing.');
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [dataVersion]);

  const handleRecAction = (rec: ActionableRecommendation) => {
    if (rec.action_type === 'create_order' && rec.recommended_reorder_qty > 0) {
      openQuickOrder({
        direction: 'inbound',
        warehouseId: rec.warehouse_id,
        productId: rec.product_id,
        productName: rec.product_name,
        quantity: rec.recommended_reorder_qty,
        supplierName: rec.supplier_name,
      });
    } else if (rec.action_type === 'add_stock') {
      openQuickStock('add', rec.product_id, rec.warehouse_id);
    } else {
      setActiveWarehouseId(rec.warehouse_id);
      setWarehouseFocusProductId(rec.product_id);
      setSelected({
        kind: 'rack',
        siteId: rec.warehouse_id,
        aisle: rec.aisle,
        rack: rec.rack,
        rackKey: `rack:${rec.warehouse_id}/${rec.aisle}/${rec.rack}`,
      });
      setActiveTab('warehouse');
    }
  };

  const handleApproval = async (id: number, approve: boolean) => {
    try {
      const res = await api.decideApproval(id, approve);
      setNotice({ kind: 'ok', text: `${res.status === 'approved' ? 'Approved' : 'Rejected'}: ${res.title}` });
      bumpDataVersion();
    } catch (err) {
      setNotice({ kind: 'err', text: err instanceof Error ? err.message : 'Approval action failed' });
    }
  };

  const handleToggleAutopilot = async () => {
    if (!data?.autopilot) return;
    const next = !data.autopilot.config.enabled;
    try {
      await api.updateAutopilotConfig({ enabled: next });
      setNotice({ kind: 'ok', text: next ? 'Autopilot turned on.' : 'Autopilot paused.' });
      bumpDataVersion();
    } catch (err) {
      setNotice({ kind: 'err', text: err instanceof Error ? err.message : 'Could not update Autopilot' });
    }
  };

  const handleRunAutopilot = async () => {
    setRunningAutopilot(true);
    try {
      const res = await api.runAutopilot();
      setNotice({
        kind: 'ok',
        text: `Autopilot scan finished: ${res.decisions_created} recommendation(s) across ${res.at_risk_skus} at-risk products.`,
      });
      bumpDataVersion();
    } catch (err) {
      setNotice({ kind: 'err', text: err instanceof Error ? err.message : 'Autopilot run failed' });
    } finally {
      setRunningAutopilot(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="page-scroll page-landing">
        <section className="hero-section">
          <h1 className="hero-title">
            Stock for here,
            <br />
            there and
            <br />
            everywhere
          </h1>
          <p className="hero-subtitle">Loading your live warehouse metrics and daily priorities...</p>
        </section>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="page-scroll">
        <div className="notice-banner notice-error" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span>{error ?? 'Unable to load daily briefing.'}</span>
          <button type="button" className="btn btn-sm" onClick={() => bumpDataVersion()}>
            Retry
          </button>
        </div>
      </div>
    );
  }

  const {
    kpis,
    finance_summary: fin,
    pending_approvals = [],
    prepared_po_drafts = [],
    open_anomalies = [],
    activity_timeline = [],
    autopilot,
  } = data;

  const urgentRecs = data.actionable_recommendations
    .filter((r) => r.rack_color === 'red' || r.rack_color === 'yellow')
    .slice(0, 6);
  const surplusRecs = data.actionable_recommendations.filter((r) => r.rack_color === 'blue').slice(0, 2);
  const attentionCount =
    kpis.critical_stockouts_count +
    open_anomalies.length +
    (fin?.predictive.is_budget_insufficient ? 1 : 0);

  return (
    <div className="page-scroll page-landing">
      {/* =========================================
          HERO SECTION — Wise-Inspired Editorial Top
          ========================================= */}
      <section className="hero-section">
        <h1 className="hero-title">
          Stock for here,
          <br />
          there and
          <br />
          everywhere
        </h1>
        <p className="hero-subtitle">
          {kpis.total_inventory_units.toLocaleString()} units tracked.{' '}
          {kpis.active_orders_count} active orders. One operating system built to predict shortages and automate your warehouse.
        </p>

        <div className="hero-actions">
          <button type="button" className="btn btn-primary btn-hero" onClick={() => openQuickStock('add')}>
            <Plus size={17} /> Receive stock
          </button>
          <button type="button" className="btn btn-hero" onClick={() => setActiveTab('warehouse')}>
            Open 3D warehouse
          </button>
        </div>

        {notice && (
          <div
            className={`notice-banner ${notice.kind === 'ok' ? 'notice-ok' : 'notice-error'}`}
            style={{ marginTop: 22, maxWidth: 640 }}
          >
            {notice.text}
          </div>
        )}
      </section>

      {/* =========================================
          BAND 1 — Live Operational Snapshot
          ========================================= */}
      <section className="band-subtle">
        <div className="band-inner">
          <div className="kpi-row-4">
            <div className="kpi-card">
              <div className="kpi-label">Available Cash Budget</div>
              <div className="kpi-value num">₹{Math.round(fin?.budget.available_budget ?? 0).toLocaleString()}</div>
              <div className="kpi-sub">
                Committed POs: ₹{Math.round(fin?.budget.committed_expenditure ?? 0).toLocaleString()}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Immediate Attention</div>
              <div
                className="kpi-value num"
                style={{ color: kpis.critical_stockouts_count > 0 ? 'var(--red)' : 'var(--green)' }}
              >
                {kpis.critical_stockouts_count}
              </div>
              <div className="kpi-sub">{kpis.predicted_shortages_count} total SKUs low or critical</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Prepared Replenishments</div>
              <div className="kpi-value num">{prepared_po_drafts.length}</div>
              <div className="kpi-sub">{pending_approvals.length} waiting for your sign-off</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Warehouse Utilization</div>
              <div className="kpi-value num">{kpis.capacity_utilization_pct.toFixed(0)}%</div>
              <div className="kpi-sub">
                {kpis.total_inventory_units.toLocaleString()} units · {kpis.active_orders_count} active orders
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* =========================================
          BAND 2 — Deep Forest Green Autopilot Strip
          ========================================= */}
      {autopilot && (
        <section className="band-forest">
          <div
            className="band-inner"
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: 24,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 18, maxWidth: 680 }}>
              <button
                type="button"
                aria-label="Toggle Autopilot"
                className={`switch-pill ${autopilot.config.enabled ? 'active' : ''}`}
                onClick={() => void handleToggleAutopilot()}
              >
                <span className="switch-thumb" />
              </button>
              <div>
                <div className="section-kicker" style={{ marginBottom: 4 }}>
                  SupplyOS Autopilot
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                  <Bot size={18} color="#9fe870" />
                  <strong style={{ fontSize: 19, letterSpacing: '-0.02em' }}>
                    {OBJECTIVE_LABELS[autopilot.config.objective] ?? autopilot.config.objective}
                  </strong>
                  <span
                    className="badge"
                    style={{
                      background: autopilot.fallback_active ? 'rgba(255,213,79,0.2)' : 'rgba(159,232,112,0.2)',
                      color: autopilot.fallback_active ? '#ffe082' : '#9fe870',
                      border: `1px solid ${autopilot.fallback_active ? 'rgba(255,213,79,0.4)' : 'rgba(159,232,112,0.45)'}`,
                    }}
                  >
                    {autopilot.fallback_active ? 'Rule Fallback' : `ML Ready · ${autopilot.confidence_pct}%`}
                  </span>
                </div>
                <div className="muted-on-dark" style={{ fontSize: 13.5, marginTop: 4 }}>
                  {autopilot.model_provenance}
                </div>
              </div>
            </div>

            <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
              <button type="button" className="btn btn-on-dark" onClick={() => setActiveTab('automations')}>
                Configure goal
              </button>
              <button
                type="button"
                className="btn btn-primary"
                disabled={runningAutopilot}
                onClick={() => void handleRunAutopilot()}
              >
                <Play size={13} /> {runningAutopilot ? 'Scanning...' : 'Scan now'}
              </button>
            </div>
          </div>
        </section>
      )}

      {/* =========================================
          BAND 3 — Daily Operational Task Inbox
          ========================================= */}
      <section className="band-light">
        <div className="band-inner">
          <div className="section-heading-block" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', flexWrap: 'wrap', gap: 16 }}>
            <div>
              <div className="section-kicker">Daily Briefing</div>
              <h2 className="section-display">What needs attention now</h2>
              <p style={{ margin: '8px 0 0', fontSize: 14.5, color: 'var(--muted)' }}>
                {attentionCount > 0 || pending_approvals.length > 0
                  ? `${attentionCount} operational item(s) flagged today · ${pending_approvals.length} prepared decision(s) awaiting approval.`
                  : 'All stock shelves, budgets, and scheduled workflows are operating normally today.'}
              </p>
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button type="button" className="btn btn-sm" onClick={() => openQuickStock('remove')}>
                Remove stock
              </button>
              <button type="button" className="btn btn-sm btn-forest" onClick={() => openQuickOrder()}>
                <ShoppingCart size={13} /> New order
              </button>
            </div>
          </div>

          <div className="task-inbox-grid">
            {/* LEFT COLUMN */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
              <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div className="section-header" style={{ marginBottom: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <ShieldCheck size={17} color="var(--forest)" />
                    <h2>Prepared Decisions Awaiting Approval</h2>
                  </div>
                  <button type="button" className="btn btn-sm" onClick={() => setActiveTab('automations')}>
                    Open SupplyFlow
                  </button>
                </div>

                {pending_approvals.length === 0 ? (
                  <div className="empty-state" style={{ padding: 16 }}>
                    No pending approvals right now. Run Autopilot or a workflow to stage replenishment drafts safely.
                  </div>
                ) : (
                  pending_approvals.map((app) => {
                    const matchingDecision = autopilot?.decisions.find((d) => d.approval_request_id === app.id);
                    return (
                      <div key={app.id} className="task-card task-card-warning">
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap' }}>
                          <div style={{ flex: 1, minWidth: 230 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                              <strong style={{ fontSize: 14 }}>{app.title}</strong>
                              {app.estimated_cost > 0 && (
                                <span className="badge badge-yellow">₹{app.estimated_cost.toLocaleString()}</span>
                              )}
                              {matchingDecision && (
                                <span className="badge badge-grey">Confidence {matchingDecision.confidence_pct}%</span>
                              )}
                            </div>
                            <div style={{ fontSize: 13, color: 'var(--muted)', marginTop: 4 }}>{app.description}</div>
                            {matchingDecision && (
                              <div style={{ fontSize: 12.5, color: 'var(--text)', marginTop: 4 }}>
                                <strong>If approved:</strong> {matchingDecision.expected_consequence}
                              </div>
                            )}
                          </div>
                          <div style={{ display: 'flex', gap: 6 }}>
                            <button type="button" className="btn btn-sm btn-primary" onClick={() => void handleApproval(app.id, true)}>
                              <Check size={12} /> Approve
                            </button>
                            <button type="button" className="btn btn-sm btn-danger" onClick={() => void handleApproval(app.id, false)}>
                              <X size={12} /> Reject
                            </button>
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}

                {prepared_po_drafts.length > 0 && (
                  <div className="notice-banner" style={{ fontSize: 12.5, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                    <span>
                      <strong>Staged PO Drafts:</strong>{' '}
                      {prepared_po_drafts
                        .slice(0, 3)
                        .map((d) => `${d.sku} (+${d.quantity} @ ₹${Math.round(d.total_cost).toLocaleString()})`)
                        .join(' · ')}
                    </span>
                    <button type="button" className="btn btn-sm" onClick={() => setActiveTab('warehouse')}>
                      Preview in 3D
                    </button>
                  </div>
                )}
              </div>

              <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div className="section-header" style={{ marginBottom: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Sparkles size={17} color="var(--forest)" />
                    <h2>Priority Restocking &amp; Alerts</h2>
                  </div>
                  <button type="button" className="btn btn-sm" onClick={() => setActiveTab('finance')}>
                    <Wallet size={12} /> Finance Planner
                  </button>
                </div>

                {fin?.predictive.is_budget_insufficient && (
                  <div className="task-card task-card-critical">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
                      <div>
                        <strong style={{ fontSize: 13.5 }}>Purchasing Budget Shortfall Predicted</strong>
                        <div style={{ fontSize: 12.5, color: 'var(--muted)', marginTop: 2 }}>
                          Predicted 30-day need (₹{Math.round(fin.predictive.expected_30d_purchase_cost).toLocaleString()}) exceeds cash by{' '}
                          <strong style={{ color: 'var(--ink)' }}>₹{Math.round(fin.predictive.budget_shortfall).toLocaleString()}</strong>.
                        </div>
                      </div>
                      <button type="button" className="btn btn-sm btn-primary" onClick={() => setActiveTab('finance')}>
                        Optimize budget
                      </button>
                    </div>
                  </div>
                )}

                {open_anomalies.slice(0, 2).map((anom) => (
                  <div key={`anom-${anom.id}`} className="task-card task-card-warning">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
                      <div style={{ flex: 1 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <AlertTriangle size={14} color="var(--yellow)" />
                          <strong style={{ fontSize: 13.5 }}>{anom.title}</strong>
                          <span className="badge badge-yellow">{anom.severity}</span>
                        </div>
                        <div style={{ fontSize: 12.5, color: 'var(--muted)', marginTop: 3 }}>{anom.explanation}</div>
                      </div>
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={async () => {
                          await api.resolveAnomaly(anom.id, 'reviewed');
                          bumpDataVersion();
                        }}
                      >
                        Mark reviewed
                      </button>
                    </div>
                  </div>
                ))}

                {urgentRecs.length === 0 && !fin?.predictive.is_budget_insufficient && open_anomalies.length === 0 ? (
                  <div className="empty-state" style={{ padding: 16 }}>
                    No urgent shortage alerts right now. All monitored warehouse racks have adequate stock coverage.
                  </div>
                ) : (
                  urgentRecs.map((rec) => {
                    const isOpen = Boolean(expandedWhy[rec.product_id]);
                    const cls = rec.rack_color === 'red' ? 'task-card-critical' : 'task-card-warning';
                    return (
                      <div key={`${rec.warehouse_id}-${rec.product_id}`} className={`task-card ${cls}`}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
                          <div style={{ flex: 1, minWidth: 220 }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                              <strong style={{ fontSize: 13.5 }}>{rec.headline}</strong>
                              <span className="badge badge-grey">{rec.warehouse_name}</span>
                            </div>
                            <div style={{ fontSize: 12.5, color: 'var(--muted)', marginTop: 3 }}>{rec.explanation}</div>
                          </div>
                          <div style={{ display: 'flex', gap: 6 }}>
                            <button
                              type="button"
                              className="btn btn-sm"
                              onClick={() => setExpandedWhy((m) => ({ ...m, [rec.product_id]: !m[rec.product_id] }))}
                            >
                              Why? {isOpen ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                            </button>
                            <button type="button" className="btn btn-sm btn-primary" onClick={() => handleRecAction(rec)}>
                              {rec.recommended_reorder_qty > 0 ? `Order ${rec.recommended_reorder_qty}` : 'Inspect'}
                            </button>
                          </div>
                        </div>
                        {isOpen && (
                          <div className="notice-banner" style={{ fontSize: 12 }}>
                            {rec.reason} · Shelf {rec.aisle}-{rec.rack} · Available: {rec.current_available} units · On order: {rec.incoming_qty} units.
                          </div>
                        )}
                      </div>
                    );
                  })
                )}

                {surplusRecs.length > 0 && (
                  <div style={{ fontSize: 12.5, color: 'var(--muted)', paddingTop: 2 }}>
                    <strong>Cash-saving note:</strong> {surplusRecs.map((s) => `${s.product_name} (${s.warehouse_name}) has excess stock`).join(' · ')}.
                  </div>
                )}
              </div>
            </div>

            {/* RIGHT COLUMN */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
              <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div className="section-header" style={{ marginBottom: 0 }}>
                  <h2>Upcoming Deliveries</h2>
                  <button type="button" className="btn btn-sm" onClick={() => setActiveTab('inventory')}>
                    All orders
                  </button>
                </div>
                {data.upcoming_deliveries.length === 0 ? (
                  <div className="empty-state" style={{ padding: 14 }}>No pending deliveries scheduled.</div>
                ) : (
                  data.upcoming_deliveries.slice(0, 5).map((d) => (
                    <div key={d.id} className="rack-item-card">
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                        <div>
                          <strong style={{ fontSize: 13 }}>
                            {d.direction === 'inbound' ? 'Inbound from' : 'Outbound to'} {d.counterpart_name}
                          </strong>
                          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 2 }}>
                            {d.items_summary} · Due {d.expected_date}
                          </div>
                        </div>
                        <button type="button" className="btn btn-sm btn-primary" onClick={() => setConfirmDelivery(d)}>
                          {d.direction === 'inbound' ? 'Receive' : 'Deliver'}
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>

              <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div className="section-header" style={{ marginBottom: 0 }}>
                  <h2>Recent Activity</h2>
                  <small>Live audit feed</small>
                </div>
                {activity_timeline.length === 0 ? (
                  <div className="empty-state" style={{ padding: 14 }}>No recent operational events recorded.</div>
                ) : (
                  activity_timeline.slice(0, 7).map((ev) => {
                    const badgeClass =
                      ev.actor === 'autopilot'
                        ? 'badge-green'
                        : ev.actor === 'supplyflow'
                          ? 'badge-yellow'
                          : ev.actor === 'supplybrain'
                            ? 'badge-blue'
                            : 'badge-grey';
                    return (
                      <div key={ev.id} className="rack-item-card" style={{ padding: '10px 12px', gap: 4 }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 11 }}>
                          <span className={`badge ${badgeClass}`} style={{ padding: '2px 8px', fontSize: 10 }}>
                            {ev.actor}
                          </span>
                          <span style={{ color: 'var(--muted)' }}>{new Date(ev.created_at).toLocaleTimeString()}</span>
                        </div>
                        <div style={{ fontSize: 12.5, color: 'var(--ink)' }}>{ev.summary}</div>
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* =========================================
          BAND 4 — Thematic Capability Bento Grid
          ========================================= */}
      <section className="band-subtle">
        <div className="band-inner">
          <div className="section-heading-block">
            <div className="section-kicker">Built for modern warehouse teams</div>
            <h2 className="section-display">One platform, zero guesswork</h2>
          </div>

          <div className="grid-3">
            <div className="bento-card bento-card-lime">
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                <div className="bento-icon">
                  <Box size={22} />
                </div>
                <div>
                  <h3>3D Digital Twin</h3>
                  <p>Search any SKU, glide straight to the rack, and preview stock health or PO draft impact in real time.</p>
                </div>
              </div>
              <button type="button" className="btn btn-forest" style={{ alignSelf: 'flex-start' }} onClick={() => setActiveTab('warehouse')}>
                Explore warehouse <ArrowRight size={14} />
              </button>
            </div>

            <div className="bento-card">
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                <div className="bento-icon">
                  <IndianRupee size={22} />
                </div>
                <div>
                  <h3>MILP Budget Planner</h3>
                  <p>Stretch every rupee with decimal-accurate cashflow forecasts and SciPy-optimized purchasing plans.</p>
                </div>
              </div>
              <button type="button" className="btn" style={{ alignSelf: 'flex-start' }} onClick={() => setActiveTab('finance')}>
                Open finance <ArrowRight size={14} />
              </button>
            </div>

            <div className="bento-card bento-card-forest">
              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                <div className="bento-icon">
                  <Workflow size={22} />
                </div>
                <div>
                  <h3>Visual Automations</h3>
                  <p>Schedule replenishment checks and route high-value purchase orders through human-in-the-loop approvals.</p>
                </div>
              </div>
              <button type="button" className="btn btn-primary" style={{ alignSelf: 'flex-start' }} onClick={() => setActiveTab('automations')}>
                Open SupplyFlow <ArrowRight size={14} />
              </button>
            </div>
          </div>
        </div>
      </section>

      <footer className="site-footer">
        <div className="band-inner" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span className="brand-mark" style={{ width: 22, height: 22, fontSize: 11 }}>
              ↗
            </span>
            <strong style={{ color: 'var(--forest)' }}>SupplyOS</strong>
            <span>— Local-first warehouse, finance &amp; AI operations.</span>
          </div>
          <span>100% local SQLite · Prophet · LightGBM · SciPy MILP</span>
        </div>
      </footer>

      {confirmDelivery && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <div className="section-header" style={{ marginBottom: 0 }}>
              <h2>Confirm Delivery</h2>
              <button type="button" className="btn btn-sm" onClick={() => setConfirmDelivery(null)}>
                Cancel
              </button>
            </div>
            <div className="notice-banner notice-warn">
              Confirm {confirmDelivery.order_number} ({confirmDelivery.total_qty} units) is delivered? Stock levels and the financial ledger will update automatically.
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn" onClick={() => setConfirmDelivery(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={async () => {
                  await api.updateOrderStatus(confirmDelivery.id, 'delivered');
                  setConfirmDelivery(null);
                  bumpDataVersion();
                }}
              >
                Confirm &amp; update
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
