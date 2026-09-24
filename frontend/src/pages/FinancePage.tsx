import { useEffect, useState } from 'react';
import { Download, Play, Plus, RefreshCw, Upload } from 'lucide-react';
import { api } from '../api/client';
import type { FinanceOverview, FinancialTransaction, OptimizationPlan, StrategyBacktestReport } from '../api/types';
import { BudgetAllocationChart, FinanceCashflowChart } from '../components/Charts';
import { useSupplyStore } from '../store/supplyStore';

export function FinancePage() {
  const { dataVersion, bumpDataVersion, setActiveTab } = useSupplyStore();

  const [tab, setTab] = useState<'overview' | 'optimizer' | 'ledger' | 'profitability'>('overview');
  const [fin, setFin] = useState<FinanceOverview | null>(null);
  const [plan, setPlan] = useState<OptimizationPlan | null>(null);
  const [strategyReport, setStrategyReport] = useState<StrategyBacktestReport | null>(null);
  const [simBudget, setSimBudget] = useState<number>(60000);
  const [transactions, setTransactions] = useState<FinancialTransaction[]>([]);
  const [profitRows, setProfitRows] = useState<
    { sku: string; name: string; unit_cost: number; selling_price: number; unit_margin: number; margin_pct: number; stock_units: number; stock_cost_value: number; stock_retail_value: number }[]
  >([]);

  const [showBudgetModal, setShowBudgetModal] = useState(false);
  const [budgetForm, setBudgetForm] = useState({ name: 'Monthly Purchasing Budget', total_budget: 180000 });
  const [showTxModal, setShowTxModal] = useState(false);
  const [txForm, setTxForm] = useState({ tx_type: 'operating_expense', amount: 4500, category: 'logistics', description: '' });
  const [confirmStagePlan, setConfirmStagePlan] = useState(false);
  const [banner, setBanner] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);

  const loadAll = async () => {
    try {
      const [ov, txs, prof] = await Promise.all([
        api.getFinanceOverview(),
        api.getTransactions(),
        api.getProfitability(),
      ]);
      setFin(ov);
      setTransactions(txs);
      setProfitRows(prof);
      setBudgetForm({ name: ov.budget.name, total_budget: ov.budget.total_budget });
      const initialSim = Math.min(5000000, Math.max(5000, Math.round(ov.budget.available_budget)));
      setSimBudget(initialSim);
      const [opt, strat] = await Promise.all([
        api.optimizePurchasing(initialSim),
        api.getStrategyComparison(60, initialSim).catch(() => null),
      ]);
      setPlan(opt);
      setStrategyReport(strat);
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Failed to load financial data' });
    }
  };

