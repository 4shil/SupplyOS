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

  useEffect(() => {
    void loadAll();
  }, [dataVersion]);

  const recalcOptimizer = async (rawVal: number) => {
    const val = Math.min(5000000, Math.max(1000, Number.isFinite(rawVal) ? rawVal : 5000));
    setSimBudget(val);
    try {
      const [opt, strat] = await Promise.all([
        api.optimizePurchasing(val),
        api.getStrategyComparison(60, val).catch(() => null),
      ]);
      setPlan(opt);
      if (strat) setStrategyReport(strat);
    } catch {
      // ignore rapid slider transitions
    }
  };

  const handleSaveBudget = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.setBudget(budgetForm);
      setShowBudgetModal(false);
      setBanner({ kind: 'ok', text: `Updated active budget to ₹${budgetForm.total_budget.toLocaleString()}.` });
      bumpDataVersion();
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Could not update budget' });
    }
  };

  const handleCreateTx = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createTransaction(txForm);
      setShowTxModal(false);
      setBanner({ kind: 'ok', text: `Recorded ₹${txForm.amount.toLocaleString()} transaction.` });
      bumpDataVersion();
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Transaction failed' });
    }
  };

  const handleStageOptimizedDrafts = async () => {
    try {
      const wfs = await api.getWorkflows();
      const rep = wfs.find(w => w.slug === 'intelligent-replenishment') ?? wfs[0];
      if (!rep) throw new Error('Intelligent Replenishment workflow not found');
      await api.executeWorkflow(rep.id, 'finance_optimizer');
      setConfirmStagePlan(false);
      setBanner({ kind: 'ok', text: 'Optimized Purchase Order drafts staged and awaiting Manager Approval in Automations.' });
      bumpDataVersion();
      setActiveTab('automations');
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Could not stage drafts' });
      setConfirmStagePlan(false);
    }
  };

  const handleCsvUpload = async (file: File) => {
    try {
      const res = await api.importFinanceCsv(file);
      setBanner({ kind: 'ok', text: `Imported ${res.imported} financial record(s).` });
      bumpDataVersion();
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'CSV import failed' });
    }
  };

  if (!fin) {
    return <div className="page-scroll"><div className="empty-state">Loading SupplyFinance...</div></div>;
  }

  return (
    <div className="page-scroll">
      {banner && <div className={`notice-banner ${banner.kind === 'ok' ? 'notice-ok' : 'notice-error'}`}>{banner.text}</div>}

