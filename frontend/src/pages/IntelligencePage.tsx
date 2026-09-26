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

