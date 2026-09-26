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

