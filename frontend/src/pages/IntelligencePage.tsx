import { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, BrainCircuit, Cpu, KeyRound, Play, RefreshCw, ShieldAlert, Sparkles, Upload } from 'lucide-react';
import { api } from '../api/client';
import type { AnomalyAlert, MLOverview, OptimizationPlan, ProductForecast, StrategyBacktestReport, SystemDiagnostics } from '../api/types';
import { ForecastLineChart, type SeriesPoint } from '../components/Charts';
import { useSupplyStore } from '../store/supplyStore';

export function IntelligencePage() {
  const { dataVersion, bumpDataVersion, setActiveTab } = useSupplyStore();
  const [subTab, setSubTab] = useState<'insights' | 'simulator' | 'evaluation' | 'settings'>('insights');

  const [overview, setOverview] = useState<MLOverview | null>(null);
  const [winners, setWinners] = useState<{ prophet_wins: number; baseline_wins: number; total: number } | null>(null);
  const [riskSummary, setRiskSummary] = useState<{
    id: number; status: string; train_rows: number; test_rows: number;
    precision: number | null; recall: number | null; f1: number | null; pr_auc: number | null;
    feature_importances: Record<string, number>; warning_message: string | null;
  } | null>(null);
  const [anomalies, setAnomalies] = useState<AnomalyAlert[]>([]);
  const [anomBench, setAnomBench] = useState<{ samples_evaluated: number; anomalies_flagged: number; precision: number; recall: number; f1: number } | null>(null);
  const [optPlan, setOptPlan] = useState<OptimizationPlan | null>(null);
  const [strategyReport, setStrategyReport] = useState<StrategyBacktestReport | null>(null);

  const [selectedProductId, setSelectedProductId] = useState<number | null>(null);
  const [forecast, setForecast] = useState<ProductForecast | null>(null);
  const [engine, setEngine] = useState<'prophet' | 'pytorch_gpu'>('prophet');
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [jobMsg, setJobMsg] = useState<string | null>(null);

  // Simulator state
  const [simScenario, setSimScenario] = useState<'demand_surge' | 'price_increase' | 'shipment_delay' | 'budget_reduction' | 'inventory_discrepancy'>('demand_surge');
  const [simMag, setSimMag] = useState(50);
  const [simResult, setSimResult] = useState<{
    alerts: string[];
    affected_racks: { warehouse: string; rack: string; from: string; to: string }[];
    workflow_reaction: string;
    simulated_budget: number;
    optimized_plan: { recommended_count: number; deferred_count: number; total_recommended_cost: number; remaining_budget: number; top_items: { sku: string; product_name: string; optimized_qty: number; estimated_cost: number; stockout_probability: number }[] };
  } | null>(null);
  const [e2eResult, setE2eResult] = useState<{
    steps_completed: number;
    approval_title: string | null;
    product_sku: string;
    available_budget: number;
    unconstrained_needed: number;
    budget_shortfall: number;
    next_step: string;
    approval_request_id?: number | null;
    approved_summary?: string | null;
  } | null>(null);

  // API & Diagnostics
  const [diagnostics, setDiagnostics] = useState<SystemDiagnostics | null>(null);
  const [endpoint, setEndpoint] = useState('https://api.openai.com/v1/chat/completions');
  const [apiKey, setApiKey] = useState('');
  const [modelName, setModelName] = useState('gpt-4o-mini');
  const [hasKey, setHasKey] = useState(false);
  const [maskedKey, setMaskedKey] = useState('');
  const [banner, setBanner] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);

  const loadAll = async () => {
    try {
      const [ov, win, rk, an, opt, strat, cfg, diag] = await Promise.all([
        api.getMLOverview(),
        api.getForecastWinners(),
        api.getRiskSummary(),
        api.getAnomalies('open'),
        api.optimizePurchasing(),
        api.getStrategyComparison(60, 55000).catch(() => null),
        api.getCopilotConfig(),
        api.getSystemDiagnostics(),
      ]);
      setOverview(ov);
      setWinners(win);
      setRiskSummary(rk.latest_run);
      setAnomalies(an.alerts);
      setAnomBench(an.benchmark);
      setOptPlan(opt);
      setStrategyReport(strat);
      setEndpoint(cfg.api_endpoint);
      setModelName(cfg.model);
      setHasKey(cfg.has_api_key);
      setMaskedKey(cfg.masked_key);
      setDiagnostics(diag);
      if (selectedProductId == null && ov.products.length > 0) {
        setSelectedProductId(ov.products[0].product_id);
      }
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Failed to load SupplyBrain' });
    }
  };

  useEffect(() => {
    void loadAll();
  }, [dataVersion]);

  useEffect(() => {
    if (selectedProductId == null) return;
    void api.getProductForecast(selectedProductId).then(setForecast).catch(() => {});
  }, [selectedProductId]);

  useEffect(() => {
    if (!activeJobId) return;
    const timer = window.setInterval(async () => {
      try {
        const j = await api.getTrainingJob(activeJobId);
        setJobMsg(`${j.status.toUpperCase()}: ${j.message} (${j.completed_products}/${j.total_products})`);
        if (j.status === 'completed' || j.status === 'failed') {
          window.clearInterval(timer);
          setActiveJobId(null);
          await loadAll();
          if (selectedProductId != null) {
            const f = await api.getProductForecast(selectedProductId);
            setForecast(f);
          }
          bumpDataVersion();
        }
      } catch {
        window.clearInterval(timer);
        setActiveJobId(null);
      }
    }, 1200);
    return () => window.clearInterval(timer);
  }, [activeJobId, selectedProductId]);

  const chartSeries: SeriesPoint[] = useMemo(() => {
    if (!forecast) return [];
    return forecast.points.map(p => ({
      label: p.date,
      actual: p.actual,
      yhat: p.yhat,
      yhatLower: p.yhat_lower,
      yhatUpper: p.yhat_upper,
      baseline: p.baseline_yhat,
    }));
  }, [forecast]);

  return (
    <div className="page-scroll">
      {banner && <div className={`notice-banner ${banner.kind === 'ok' ? 'notice-ok' : 'notice-error'}`}>{banner.text}</div>}

      <div className="panel" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className={`btn btn-sm ${subTab === 'insights' ? 'btn-primary' : ''}`} onClick={() => setSubTab('insights')}>
            <ShieldAlert size={13} /> SupplyBrain Alerts ({anomalies.length})
          </button>
          <button type="button" className={`btn btn-sm ${subTab === 'simulator' ? 'btn-primary' : ''}`} onClick={() => setSubTab('simulator')}>
            <Sparkles size={13} /> Scenario Simulator &amp; E2E Demo
          </button>
          <button type="button" className={`btn btn-sm ${subTab === 'evaluation' ? 'btn-primary' : ''}`} onClick={() => setSubTab('evaluation')}>
            <BrainCircuit size={13} /> Model Training &amp; Evaluation
          </button>
          <button type="button" className={`btn btn-sm ${subTab === 'settings' ? 'btn-primary' : ''}`} onClick={() => setSubTab('settings')}>
            <KeyRound size={13} /> Advanced Settings &amp; Diagnostics
          </button>
        </div>

        <div style={{ display: 'flex', gap: 8 }}>
          <button
            type="button"
            className="btn btn-sm"
            onClick={async () => {
              const res = await api.scanAnomalies();
              setBanner({ kind: 'ok', text: `Isolation Forest scanned ${res.samples_evaluated} SKUs and flagged ${res.anomalies_flagged} reviewable alert(s).` });
              await loadAll();
            }}
          >
            <RefreshCw size={12} /> Scan Anomalies
          </button>
          <button
            type="button"
            className="btn btn-sm btn-primary"
            onClick={async () => {
              const res = await api.trainRiskClassifier();
              setBanner({ kind: 'ok', text: `LightGBM Stockout Classifier trained (F1=${res.f1}, PR-AUC=${res.pr_auc}).` });
              await loadAll();
            }}
          >
            Train Risk Classifier
          </button>
        </div>
      </div>

      {subTab === 'insights' && (
        <div className="grid-2">
          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <div>
                <h2><AlertTriangle size={14} style={{ verticalAlign: 'text-bottom', marginRight: 5 }} />Reviewable Anomaly Alerts (Isolation Forest)</h2>
                <small>Unusual movements, demand spikes, and expense shifts flagged for human review</small>
              </div>
            </div>
            {anomalies.length === 0 ? (
              <div className="notice-banner notice-ok">No open anomaly alerts. Click Scan Anomalies to run a fresh check.</div>
            ) : (
              anomalies.map(a => (
                <div key={a.id} className="rack-item-card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <strong style={{ fontSize: 13 }}>{a.title}</strong>
                    <span className={`badge ${a.severity === 'high' ? 'badge-red' : 'badge-yellow'}`}>{a.severity}</span>
                  </div>
                  <div style={{ fontSize: 11, color: '#8fa2ad' }}>{a.explanation}</div>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={async () => {
                        await api.resolveAnomaly(a.id, 'reviewed');
                        await loadAll();
                      }}
                    >
                      Mark Reviewed
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={async () => {
                        await api.resolveAnomaly(a.id, 'dismissed');
                        await loadAll();
                      }}
                    >
                      Dismiss
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>

          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <div>
                <h2>LightGBM Stockout Risk &amp; Feature Drivers</h2>
                <small>Explainable features driving automated replenishment decisions</small>
              </div>
            </div>
            {riskSummary ? (
              <>
                <div className="kpi-row-4">
                  <div className="kpi-box"><span className="kpi-label">Precision</span><span className="kpi-value" style={{ fontSize: 18 }}>{riskSummary.precision ?? '—'}</span></div>
                  <div className="kpi-box"><span className="kpi-label">Recall</span><span className="kpi-value" style={{ fontSize: 18 }}>{riskSummary.recall ?? '—'}</span></div>
                  <div className="kpi-box"><span className="kpi-label">F1 Score</span><span className="kpi-value" style={{ fontSize: 18, color: '#4ade80' }}>{riskSummary.f1 ?? '—'}</span></div>
                  <div className="kpi-box"><span className="kpi-label">PR-AUC</span><span className="kpi-value" style={{ fontSize: 18, color: '#ffb43c' }}>{riskSummary.pr_auc ?? '—'}</span></div>
                </div>
                <div style={{ fontSize: 11, color: '#8fa2ad' }}>Top Feature Contributions:</div>
                {Object.entries(riskSummary.feature_importances)
                  .sort((a, b) => b[1] - a[1])
                  .slice(0, 6)
                  .map(([feat, imp]) => (
                    <div key={feat} style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, borderBottom: '1px solid #1e2b33', paddingBottom: 4 }}>
                      <code>{feat}</code>
                      <strong>{(imp * 100).toFixed(1)}%</strong>
                    </div>
                  ))}
              </>
            ) : (
              <div className="notice-banner">Click "Train Risk Classifier" above to train LightGBM on historical stockout windows.</div>
            )}
          </div>
        </div>
      )}

      {subTab === 'simulator' && (
        <div className="grid-2">
          {/* Isolated What-If Simulator */}
          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <div>
                <h2>Isolated Scenario Simulator</h2>
                <small>Test disruptions without altering real inventory or accounting records</small>
              </div>
            </div>
            <div className="form-grid">
              <label className="field">
                Disruption Scenario
                <select value={simScenario} onChange={e => setSimScenario(e.target.value as typeof simScenario)}>
                  <option value="demand_surge">Sudden Demand Increase</option>
                  <option value="price_increase">Supplier Price Increase</option>
                  <option value="shipment_delay">Delayed Inbound Shipment</option>
                  <option value="budget_reduction">Purchasing Budget Reduction</option>
                  <option value="inventory_discrepancy">Unexpected Inventory Discrepancy</option>
                </select>
              </label>
              <label className="field">
                Impact Magnitude ({simMag}%)
                <input type="number" min={10} max={250} value={simMag} onChange={e => setSimMag(Number(e.target.value))} />
              </label>
            </div>
            <button
              type="button"
              className="btn btn-primary"
              style={{ width: 'fit-content' }}
              onClick={async () => {
                const res = await api.runSimulation({ scenario: simScenario, magnitude_pct: simMag });
                setSimResult(res);
              }}
            >
              <Play size={13} /> Run Isolated Simulation
            </button>

            {simResult && (
              <div className="rack-item-card" style={{ gap: 8 }}>
                <strong style={{ color: '#ffb43c' }}>Simulation Impact Preview (Isolated — No DB Changes)</strong>
                {simResult.alerts.map((al, i) => (
                  <div key={i} className="notice-banner notice-warn" style={{ fontSize: 12 }}>{al}</div>
                ))}
                <div style={{ fontSize: 12 }}><strong>SupplyFlow Reaction:</strong> {simResult.workflow_reaction}</div>
                {simResult.affected_racks.length > 0 && (
                  <div style={{ fontSize: 11, color: '#8fa2ad' }}>
                    3D Rack Impact: {simResult.affected_racks.map(r => `${r.warehouse} ${r.rack} (${r.from} → ${r.to})`).join(', ')}
                  </div>
                )}
                <div style={{ fontSize: 12 }}>
                  MILP Re-Optimization: <strong>{simResult.optimized_plan.recommended_count} SKU(s)</strong> funded within ₹{simResult.simulated_budget.toLocaleString()} ({simResult.optimized_plan.deferred_count} deferred).
                </div>
              </div>
            )}
          </div>

          {/* Mandatory 11-Step E2E Intelligence Demonstration */}
          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <div>
                <h2>Mandatory 11-Step End-to-End Intelligence Demo</h2>
                <small>Runs the complete live loop from demand spike → Prophet → LightGBM → 3D racks → SupplyFlow → MILP → Manager Approval</small>
              </div>
            </div>
            <div style={{ fontSize: 12, color: '#9ab0bc', lineHeight: 1.55 }}>
              1. Demand surges on <code>ELEC-101</code> → 2. Prophet updates 30d forecast → 3. SupplyBrain flags stockout risk → 4. 3D racks turn Red/Yellow → 5. SupplyFlow triggers <em>Intelligent Replenishment</em> → 6. SupplyFinance detects tight budget → 7. SciPy MILP optimizes purchases → 8. PO drafts await approval → 9-11. Approve on Overview or Automations!
            </div>
            <button
              type="button"
              className="btn btn-primary"
              style={{ width: 'fit-content' }}
              onClick={async () => {
                const res = await api.runMandatoryE2EScenario();
                setE2eResult(res);
                bumpDataVersion();
                await loadAll();
              }}
            >
              <Sparkles size={14} /> Run 11-Step E2E Scenario (Steps 1–8)
            </button>

            {e2eResult && (
              <div className="rack-item-card" style={{ borderColor: '#4ade8055' }}>
                <strong style={{ color: '#4ade80' }}>Steps 1–8 Executed Successfully!</strong>
                <div style={{ fontSize: 12 }}>
                  SKU: <strong>{e2eResult.product_sku}</strong> · Available Budget: <strong>₹{e2eResult.available_budget.toLocaleString()}</strong> vs Unconstrained Need: <strong>₹{e2eResult.unconstrained_needed.toLocaleString()}</strong>
                </div>
                <div className="notice-banner notice-warn" style={{ fontSize: 12 }}>
                  <strong>Pending Approval:</strong> {e2eResult.approval_title ?? 'Review PO drafts'}. {e2eResult.next_step}
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  {!e2eResult.approved_summary && e2eResult.approval_request_id && (
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      onClick={async () => {
                        const finRes = await api.approveMandatoryE2EScenario(e2eResult.approval_request_id);
                        setE2eResult(prev => (prev ? { ...prev, approved_summary: `Steps 9–11 completed in sandbox: ${finRes.orders_created} PO(s) created; remaining sandbox budget ₹${finRes.remaining_sandbox_budget.toLocaleString()}. Operational DB untouched.` } : prev));
                      }}
                    >
                      Approve Sandbox Plan (Steps 9–11)
                    </button>
                  )}
                  <button type="button" className="btn btn-sm" onClick={() => setActiveTab('warehouse')}>
                    Inspect 3D Warehouse
                  </button>
                </div>
                {e2eResult.approved_summary && (
                  <div className="notice-banner notice-ok" style={{ fontSize: 12 }}>
                    {e2eResult.approved_summary}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {subTab === 'evaluation' && overview && (
        <>
          <div className="kpi-row">
            <div className="kpi-box">
              <span className="kpi-label">Prophet vs Baseline</span>
              <span className="kpi-value" style={{ fontSize: 18 }}>{winners?.prophet_wins ?? 0} / {winners?.total ?? 0}</span>
              <span className="kpi-sub">SKUs where Prophet beats Moving Avg</span>
            </div>
            <div className="kpi-box">
              <span className="kpi-label">Forecast MAE / RMSE / WAPE</span>
              <span className="kpi-value" style={{ fontSize: 17 }}>
                {overview.summary.avg_prophet_mae ?? '—'} / {overview.summary.avg_prophet_rmse ?? '—'} / {overview.summary.avg_prophet_wape ?? '—'}%
              </span>
              <span className="kpi-sub">Baseline WAPE: {overview.summary.avg_baseline_wape ?? '—'}%</span>
            </div>
            <div className="kpi-box">
              <span className="kpi-label">LightGBM Risk (F1 / PR-AUC)</span>
              <span className="kpi-value" style={{ fontSize: 18 }}>{riskSummary?.f1 ?? '—'} / {riskSummary?.pr_auc ?? '—'}</span>
              <span className="kpi-sub">P={riskSummary?.precision ?? '—'} · R={riskSummary?.recall ?? '—'}</span>
            </div>
            <div className="kpi-box">
              <span className="kpi-label">Isolation Forest (Synthetic Calibration)</span>
              <span className="kpi-value" style={{ fontSize: 18 }}>{anomBench?.precision ?? '—'} / {anomBench?.recall ?? '—'}</span>
              <span className="kpi-sub">P / R (F1={anomBench?.f1 ?? '—'}) · Live Alerts: {anomalies.length}</span>
            </div>
            <div className="kpi-box">
              <span className="kpi-label">MILP vs Fixed Threshold</span>
              <span className="kpi-value" style={{ fontSize: 18, color: '#4ade80' }}>
                {optPlan?.comparison_vs_fixed_threshold.shortage_risk_covered_pct ?? '—'}% vs {optPlan?.comparison_vs_fixed_threshold.fixed_shortage_risk_covered_pct ?? '—'}%
              </span>
              <span className="kpi-sub">Budget-compliant shortage coverage</span>
            </div>
          </div>

          {(overview.dataset.demand_sources || overview.dataset.snapshot_sources) && (
            <div className="notice-banner" style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, fontSize: 11.5 }}>
              <span>
                <strong>Dataset Provenance:</strong>{' '}
                Demand rows: {Object.entries(overview.dataset.demand_sources ?? {}).map(([k, v]) => `${k}=${v}`).join(', ') || 'none'} ·{' '}
                Inventory snapshots: {Object.entries(overview.dataset.snapshot_sources ?? {}).map(([k, v]) => `${k}=${v}`).join(', ') || 'none'}
              </span>
              <span className="muted">Chronological holdout splits enforced — synthetic calibration kept separate from operational alerts</span>
            </div>
          )}

          {strategyReport && (
            <div className="panel table-wrap">
              <div className="section-header">
                <div>
                  <h2>60-Day Strategy Comparison Backtest</h2>
                  <small>{strategyReport.provenance_note}</small>
                </div>
              </div>
              <table>
                <thead>
                  <tr>
                    <th>Replenishment Strategy</th>
                    <th>Stockouts</th>
                    <th>Unmet Demand</th>
                    <th>Availability</th>
                    <th>Spend</th>
                    <th>Simulated Profit</th>
                  </tr>
                </thead>
                <tbody>
                  {strategyReport.strategies.map((s) => (
                    <tr key={s.strategy_id}>
                      <td><strong>{s.strategy_label}</strong></td>
                      <td className="num">{s.stockout_events} ({s.stockout_frequency_pct}%)</td>
                      <td className="num">{s.unmet_demand_units} units</td>
                      <td className="num" style={{ color: '#4ade80' }}>{s.inventory_availability_pct}%</td>
                      <td className="num">₹{s.total_purchasing_spend.toLocaleString()}</td>
                      <td className="num">₹{s.simulated_realized_profit.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="panel" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <select value={selectedProductId ?? ''} onChange={e => setSelectedProductId(Number(e.target.value))} style={{ minWidth: 260 }}>
                {overview.products.map(p => (
                  <option key={p.product_id} value={p.product_id}>{p.sku} — {p.name} ({p.model_type ?? 'prophet'})</option>
                ))}
              </select>
              {selectedProductId && (
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={!!activeJobId}
                  onClick={async () => {
                    const res = await api.trainModels([selectedProductId], engine);
                    setActiveJobId(res.job_id);
                  }}
                >
                  Retrain SKU
                </button>
              )}
            </div>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <select value={engine} onChange={e => setEngine(e.target.value as 'prophet' | 'pytorch_gpu')}>
                <option value="prophet">Prophet Time-Series (CPU)</option>
                <option value="pytorch_gpu" disabled={!overview.hardware?.gpu_available}>
                  PyTorch Neural Net ({overview.hardware?.gpu_available ? 'CUDA GPU' : 'GPU Unavailable'})
                </option>
              </select>
              <button
                type="button"
                className="btn btn-sm btn-primary"
                disabled={!!activeJobId}
                onClick={async () => {
                  const res = await api.trainModels(undefined, engine);
                  setActiveJobId(res.job_id);
                }}
              >
                <Play size={13} /> {activeJobId ? 'Training...' : 'Train All SKUs'}
              </button>
            </div>
          </div>

          {jobMsg && <div className="notice-banner notice-warn">{jobMsg}</div>}

          {forecast && (
            <div className="panel">
              <div className="section-header">
                <h2>{forecast.sku} — Actual vs Predicted (Chronological Split + 30d Forecast)</h2>
                <span className="badge badge-green">{forecast.model_type === 'pytorch_gpu' ? 'PyTorch GPU' : 'Prophet'} · MAE {forecast.mae ?? '—'} · WAPE {forecast.wape ?? '—'}%</span>
              </div>
              {forecast.warning_message ? (
                <div className="notice-banner notice-warn">{forecast.warning_message}</div>
              ) : (
                <ForecastLineChart
                  data={chartSeries}
                  height={250}
                  modelLabel={forecast.model_type === 'pytorch_gpu' ? 'PyTorch GPU Forecast' : 'Prophet Forecast'}
                />
              )}
            </div>
          )}
        </>
      )}

      {subTab === 'settings' && (
        <div className="grid-2">
          <form
            className="panel"
            style={{ display: 'flex', flexDirection: 'column', gap: 10 }}
            onSubmit={async e => {
              e.preventDefault();
              const saved = await api.saveCopilotConfig({ api_endpoint: endpoint, api_key: apiKey || undefined, model: modelName });
              setHasKey(saved.has_api_key);
              setMaskedKey(saved.masked_key);
              setApiKey('');
              setBanner({ kind: 'ok', text: 'External LLM API credentials saved on backend.' });
            }}
          >
            <h2 style={{ margin: 0, fontSize: 15 }}>External LLM Configuration (Optional)</h2>
            <label className="field">API Endpoint<input required value={endpoint} onChange={e => setEndpoint(e.target.value)} /></label>
            <label className="field">Model<input required value={modelName} onChange={e => setModelName(e.target.value)} /></label>
            <label className="field">
              API Key {hasKey ? `(Saved: ${maskedKey})` : '(Optional)'}
              <input type="password" value={apiKey} onChange={e => setApiKey(e.target.value)} placeholder={hasKey ? 'Leave blank to keep existing' : 'sk-...'} />
            </label>
            <button type="submit" className="btn btn-primary" style={{ width: 'fit-content' }}>Save API Config</button>
          </form>

          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <h2 style={{ margin: 0, fontSize: 15 }}><Cpu size={14} style={{ verticalAlign: 'text-bottom', marginRight: 5 }} />Datasets &amp; System Diagnostics</h2>
            <label className="btn btn-sm" style={{ width: 'fit-content', cursor: 'pointer' }}>
              <Upload size={13} /> Import Historical Demand CSV
              <input
                type="file"
                accept=".csv"
                style={{ display: 'none' }}
                onChange={async e => {
                  const f = e.target.files?.[0];
                  if (f) {
                    const res = await api.importDemandCsv(f);
                    setBanner({ kind: 'ok', text: `Imported ${res.imported_rows} demand rows.` });
                  }
                  e.target.value = '';
                }}
              />
            </label>
            {diagnostics && (
              <div className="kv-grid">
                <div className="kv-cell"><span>Hardware</span><strong>{diagnostics.hardware.gpu_available ? diagnostics.hardware.device_name : 'CPU'}</strong></div>
                <div className="kv-cell"><span>SQLite Size</span><strong>{diagnostics.database.size_kb} KB</strong></div>
                <div className="kv-cell"><span>Demand Rows</span><strong>{diagnostics.database.demand_history_rows.toLocaleString()}</strong></div>
                <div className="kv-cell"><span>Workflows / Fin Txs</span><strong>{diagnostics.database.workflows} / {diagnostics.database.financial_transactions}</strong></div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
