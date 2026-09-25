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

