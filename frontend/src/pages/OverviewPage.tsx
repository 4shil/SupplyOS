import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  Box,
  Check,
  ChevronDown,
  ChevronUp,
  Minus,
  Play,
  Plus,
  ShieldCheck,
  ShoppingCart,
  Sparkles,
  Wallet,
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
      <div className="page-scroll">
        <div className="empty-state">Preparing today's operational task inbox...</div>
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
    <div className="page-scroll">
      {notice && (
        <div className={`notice-banner ${notice.kind === 'ok' ? 'notice-ok' : 'notice-error'}`}>{notice.text}</div>
      )}

      {/* Daily Header + Common Actions */}
      <div className="panel" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <strong style={{ fontSize: 16 }}>Today's Operational Task Inbox</strong>
            {data.is_demo_dataset && <span className="badge badge-yellow">Demo Data</span>}
          </div>
          <div style={{ fontSize: 12.5, color: '#9ab0bc', marginTop: 3 }}>
            {attentionCount > 0 || pending_approvals.length > 0
              ? `${attentionCount} operational item(s) need attention today · ${pending_approvals.length} prepared decision(s) waiting for your approval.`
              : 'All stock shelves, budgets, and scheduled workflows are operating normally today.'}
          </div>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className="btn btn-sm btn-primary" onClick={() => openQuickStock('add')}>
            <Plus size={13} /> Receive Stock
          </button>
          <button type="button" className="btn btn-sm" onClick={() => openQuickStock('remove')}>
            <Minus size={13} /> Remove Stock
          </button>
          <button type="button" className="btn btn-sm" onClick={() => openQuickOrder()}>
            <ShoppingCart size={13} /> New Order
          </button>
          <button type="button" className="btn btn-sm" onClick={() => setActiveTab('warehouse')}>
            <Box size={13} /> 3D Warehouse
          </button>
        </div>
      </div>

      {/* Autopilot Operational Strip */}
      {autopilot && (
        <div
          className="panel"
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: 12,
            borderColor: autopilot.config.enabled ? 'rgba(74, 222, 128, 0.35)' : undefined,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <button
              type="button"
              aria-label="Toggle Autopilot"
              className={`switch-pill ${autopilot.config.enabled ? 'active' : ''}`}
              onClick={() => void handleToggleAutopilot()}
            >
              <span className="switch-thumb" />
            </button>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <Bot size={14} color="#ffb43c" />
                <strong style={{ fontSize: 13.5 }}>Autopilot:</strong>
                <span>{OBJECTIVE_LABELS[autopilot.config.objective] ?? autopilot.config.objective}</span>
                <span className={`badge ${autopilot.fallback_active ? 'badge-yellow' : 'badge-green'}`}>
                  {autopilot.fallback_active ? 'Rule Fallback' : `ML Ready (${autopilot.confidence_pct}%)`}
                </span>
              </div>
              <div style={{ fontSize: 11.5, color: '#8fa2ad', marginTop: 2 }}>
                {autopilot.model_provenance}
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <button type="button" className="btn btn-sm" onClick={() => setActiveTab('automations')}>
              Configure Goal
            </button>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              disabled={runningAutopilot}
              onClick={() => void handleRunAutopilot()}
            >
              <Play size={12} /> {runningAutopilot ? 'Scanning...' : 'Scan Now'}
            </button>
          </div>
        </div>
      )}

      {/* High-Signal Snapshot Bar */}
      <div className="kpi-row kpi-row-4">
        <div className="kpi-card">
          <div className="kpi-label">Available Cash Budget</div>
          <div className="kpi-value num">₹{Math.round(fin?.budget.available_budget ?? 0).toLocaleString()}</div>
          <div style={{ fontSize: 11, color: '#8fa2ad' }}>
            Committed POs: ₹{Math.round(fin?.budget.committed_expenditure ?? 0).toLocaleString()}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Immediate Attention</div>
          <div className="kpi-value num" style={{ color: kpis.critical_stockouts_count > 0 ? '#f87171' : '#4ade80' }}>
            {kpis.critical_stockouts_count}
          </div>
          <div style={{ fontSize: 11, color: '#8fa2ad' }}>
            {kpis.predicted_shortages_count} total SKUs low or critical
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Prepared Replenishments</div>
          <div className="kpi-value num" style={{ color: '#ffb43c' }}>
            {prepared_po_drafts.length}
          </div>
          <div style={{ fontSize: 11, color: '#8fa2ad' }}>
            {pending_approvals.length} waiting for your sign-off
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Warehouse Utilization</div>
          <div className="kpi-value num">{kpis.capacity_utilization_pct.toFixed(0)}%</div>
          <div style={{ fontSize: 11, color: '#8fa2ad' }}>
            {kpis.total_inventory_units.toLocaleString()} stored units · {kpis.active_orders_count} active orders
          </div>
        </div>
      </div>

      {/* Main 2-Column Daily Inbox */}
      <div className="task-inbox-grid">
        {/* LEFT: Prepared Approvals + Needs Attention Now */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {/* Decisions Awaiting Approval */}
          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <ShieldCheck size={15} color="#ffb43c" />
                <h2>Prepared Decisions Awaiting Your Approval</h2>
              </div>
              <button type="button" className="btn btn-sm" onClick={() => setActiveTab('automations')}>
                Open SupplyFlow
              </button>
            </div>

            {pending_approvals.length === 0 ? (
              <div className="empty-state" style={{ padding: 14 }}>
                No pending approvals right now. Run Autopilot or an automated workflow to stage replenishment drafts safely.
              </div>
            ) : (
              pending_approvals.map((app) => {
                const matchingDecision = autopilot?.decisions.find((d) => d.approval_request_id === app.id);
                return (
                  <div key={app.id} className="task-card task-card-warning">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
                      <div style={{ flex: 1, minWidth: 230 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                          <strong style={{ fontSize: 13.5 }}>{app.title}</strong>
                          {app.estimated_cost > 0 && (
                            <span className="badge badge-yellow">Cost: ₹{app.estimated_cost.toLocaleString()}</span>
                          )}
                          {matchingDecision && (
                            <span className="badge badge-grey">Confidence {matchingDecision.confidence_pct}%</span>
                          )}
                        </div>
                        <div style={{ fontSize: 12, color: '#cbd5e1', marginTop: 4 }}>{app.description}</div>
                        {matchingDecision && (
                          <div style={{ fontSize: 11.5, color: '#9ab0bc', marginTop: 4 }}>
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
              <div className="notice-banner" style={{ fontSize: 11.5, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                <span>
                  <strong>Staged PO Drafts:</strong>{' '}
                  {prepared_po_drafts
                    .slice(0, 3)
                    .map((d) => `${d.sku} (+${d.quantity} @ ₹${Math.round(d.total_cost).toLocaleString()})`)
                    .join(' · ')}
                </span>
                <button type="button" className="btn btn-sm" onClick={() => setActiveTab('warehouse')}>
                  Preview in 3D Twin
                </button>
              </div>
            )}
          </div>

          {/* Priority Operational Tasks */}
          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Sparkles size={15} color="#ffb43c" />
                <h2>What Needs Attention Now</h2>
              </div>
              <button type="button" className="btn btn-sm" onClick={() => setActiveTab('finance')}>
                <Wallet size={12} /> Finance Planner
              </button>
            </div>

            {fin?.predictive.is_budget_insufficient && (
              <div className="task-card task-card-critical">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                  <div>
                    <strong style={{ fontSize: 13 }}>Purchasing Budget Shortfall Predicted</strong>
                    <div style={{ fontSize: 12, color: '#cbd5e1', marginTop: 2 }}>
                      Predicted 30-day restocking need (₹{Math.round(fin.predictive.expected_30d_purchase_cost).toLocaleString()}) exceeds available cash by{' '}
                      <strong>₹{Math.round(fin.predictive.budget_shortfall).toLocaleString()}</strong>.
                    </div>
                  </div>
                  <button type="button" className="btn btn-sm btn-primary" onClick={() => setActiveTab('finance')}>
                    Optimize Budget
                  </button>
                </div>
              </div>
            )}

            {open_anomalies.slice(0, 2).map((anom) => (
              <div key={`anom-${anom.id}`} className="task-card task-card-warning">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <AlertTriangle size={13} color="#fbbf24" />
                      <strong style={{ fontSize: 13 }}>{anom.title}</strong>
                      <span className="badge badge-yellow">{anom.severity}</span>
                    </div>
                    <div style={{ fontSize: 11.5, color: '#9ab0bc', marginTop: 3 }}>{anom.explanation}</div>
                  </div>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={async () => {
                      await api.resolveAnomaly(anom.id, 'reviewed');
                      bumpDataVersion();
                    }}
                  >
                    Mark Reviewed
                  </button>
                </div>
              </div>
            ))}

            {urgentRecs.length === 0 && !fin?.predictive.is_budget_insufficient && open_anomalies.length === 0 ? (
              <div className="empty-state" style={{ padding: 14 }}>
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
                          <strong style={{ fontSize: 13 }}>{rec.headline}</strong>
                          <span className="badge badge-grey">{rec.warehouse_name}</span>
                        </div>
                        <div style={{ fontSize: 12, color: '#cbd5e1', marginTop: 3 }}>{rec.explanation}</div>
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
                      <div className="notice-banner" style={{ fontSize: 11.5 }}>
                        {rec.reason} · Shelf {rec.aisle}-{rec.rack} · Available: {rec.current_available} units · On order: {rec.incoming_qty} units.
                      </div>
                    )}
                  </div>
                );
              })
            )}

            {surplusRecs.length > 0 && (
              <div style={{ fontSize: 11.5, color: '#9ab0bc', paddingTop: 2 }}>
                <strong>Cash-saving note:</strong> {surplusRecs.map((s) => `${s.product_name} (${s.warehouse_name}) has excess stock`).join(' · ')}.
              </div>
            )}
          </div>
        </div>

        {/* RIGHT: Upcoming Deliveries + Automated Activity Timeline */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <h2>Upcoming Deliveries</h2>
              <button type="button" className="btn btn-sm" onClick={() => setActiveTab('inventory')}>
                All Orders
              </button>
            </div>
            {data.upcoming_deliveries.length === 0 ? (
              <div className="empty-state" style={{ padding: 14 }}>No pending deliveries scheduled.</div>
            ) : (
              data.upcoming_deliveries.slice(0, 5).map((d) => (
                <div key={d.id} className="rack-item-card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                    <div>
                      <strong style={{ fontSize: 12.5 }}>
                        {d.direction === 'inbound' ? 'Inbound from' : 'Outbound to'} {d.counterpart_name}
                      </strong>
                      <div style={{ fontSize: 11, color: '#8fa2ad', marginTop: 2 }}>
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

          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <h2>Recent Automated &amp; Team Activity</h2>
              <small>Live audit feed</small>
            </div>
            {activity_timeline.length === 0 ? (
              <div className="empty-state" style={{ padding: 14 }}>No recent operational events recorded.</div>
            ) : (
              activity_timeline.slice(0, 8).map((ev) => {
                const actorColor =
                  ev.actor === 'autopilot'
                    ? '#4ade80'
                    : ev.actor === 'supplyflow'
                      ? '#ffb43c'
                      : ev.actor === 'supplybrain'
                        ? '#60a5fa'
                        : '#94a3b8';
                return (
                  <div key={ev.id} className="rack-item-card" style={{ padding: '8px 10px', gap: 3 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 10 }}>
                      <span style={{ textTransform: 'uppercase', fontWeight: 700, color: actorColor }}>{ev.actor}</span>
                      <span style={{ color: '#6f8594' }}>{new Date(ev.created_at).toLocaleTimeString()}</span>
                    </div>
                    <div style={{ fontSize: 11.5, color: '#d7e0e6' }}>{ev.summary}</div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>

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
                Confirm &amp; Update
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
