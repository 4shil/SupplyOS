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

      <div className="panel" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className={`btn btn-sm ${tab === 'overview' ? 'btn-primary' : ''}`} onClick={() => setTab('overview')}>
            Financial Overview
          </button>
          <button type="button" className={`btn btn-sm ${tab === 'optimizer' ? 'btn-primary' : ''}`} onClick={() => setTab('optimizer')}>
            Budget Optimizer &amp; What-If
          </button>
          <button type="button" className={`btn btn-sm ${tab === 'ledger' ? 'btn-primary' : ''}`} onClick={() => setTab('ledger')}>
            Ledger ({transactions.length})
          </button>
          <button type="button" className={`btn btn-sm ${tab === 'profitability' ? 'btn-primary' : ''}`} onClick={() => setTab('profitability')}>
            Product Margins
          </button>
        </div>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className="btn btn-sm" onClick={() => setShowBudgetModal(true)}>
            Edit Monthly Budget
          </button>
          <button type="button" className="btn btn-sm btn-primary" onClick={() => setShowTxModal(true)}>
            <Plus size={13} /> Record Expense / Sale
          </button>
        </div>
      </div>

      {tab === 'overview' && (
        <>
          <div className="kpi-row">
            <div className="kpi-box">
              <span className="kpi-label">Active Budget</span>
              <span className="kpi-value">₹{fin.budget.total_budget.toLocaleString()}</span>
              <span className="kpi-sub">{fin.budget.name}</span>
            </div>
            <div className={`kpi-box ${fin.predictive.is_budget_insufficient ? 'warn' : ''}`}>
              <span className="kpi-label">Available Funds</span>
              <span className="kpi-value" style={{ color: '#4ade80' }}>₹{fin.budget.available_budget.toLocaleString()}</span>
              <span className="kpi-sub">{fin.budget.utilization_pct}% used or committed</span>
            </div>
            <div className="kpi-box">
              <span className="kpi-label">Committed / Completed</span>
              <span className="kpi-value" style={{ fontSize: 19 }}>
                ₹{fin.budget.committed_expenditure.toLocaleString()} / ₹{fin.budget.completed_expenditure.toLocaleString()}
              </span>
              <span className="kpi-sub">Open POs vs settled spend</span>
            </div>
            <div className="kpi-box">
              <span className="kpi-label">Sales Revenue / Gross Profit</span>
              <span className="kpi-value" style={{ fontSize: 19 }}>
                ₹{fin.performance.sales_revenue.toLocaleString()} / ₹{fin.performance.gross_profit.toLocaleString()}
              </span>
              <span className="kpi-sub">Completed sales this period</span>
            </div>
            <div className="kpi-box">
              <span className="kpi-label">Inventory Valuation</span>
              <span className="kpi-value">₹{fin.performance.inventory_valuation.toLocaleString()}</span>
              <span className="kpi-sub">Retail value: ₹{fin.performance.potential_retail_value.toLocaleString()}</span>
            </div>
          </div>

          <div className="grid-2">
            <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div className="section-header" style={{ marginBottom: 0 }}>
                <div>
                  <h2>Predictive Financial Intelligence (SupplyBrain)</h2>
                  <small>Clearly separating predicted future costs from actual &amp; committed spend</small>
                </div>
              </div>

              <div className={`notice-banner ${fin.predictive.is_budget_insufficient ? 'notice-error' : 'notice-ok'}`}>
                {fin.predictive.is_budget_insufficient ? (
                  <>
                    <strong>Predicted Budget Shortfall: ₹{fin.predictive.budget_shortfall.toLocaleString()}</strong>
                    <div style={{ fontSize: 11, marginTop: 3 }}>
                      Expected 30-day replenishment cost (₹{fin.predictive.expected_30d_purchase_cost.toLocaleString()}) exceeds available budget (₹{fin.budget.available_budget.toLocaleString()}). Use the MILP Budget Optimizer to prioritize high-impact purchases.
                    </div>
                  </>
                ) : (
                  <>
                    <strong>Budget Healthy:</strong> Available funds cover predicted 30-day replenishment needs (₹{fin.predictive.expected_30d_purchase_cost.toLocaleString()}).
                  </>
                )}
              </div>

              <div className="kv-grid">
                <div className="kv-cell">
                  <span>Expected 30d Purchase Need</span>
                  <strong>₹{fin.predictive.expected_30d_purchase_cost.toLocaleString()}</strong>
                </div>
                <div className="kv-cell">
                  <span>Budget Exhaustion Estimate</span>
                  <strong>
                    {fin.predictive.days_until_budget_exhaustion != null
                      ? `~${fin.predictive.days_until_budget_exhaustion} days (${fin.predictive.predicted_exhaustion_date})`
                      : 'No active spend rate'}
                  </strong>
                </div>
                <div className="kv-cell">
                  <span>Overstock Capital Tied Up</span>
                  <strong style={{ color: '#60a5fa' }}>₹{fin.predictive.overstock_capital_exposure.toLocaleString()}</strong>
                </div>
                <div className="kv-cell">
                  <span>Margin at Risk from Stockouts</span>
                  <strong style={{ color: '#f87171' }}>₹{fin.predictive.stockout_margin_at_risk.toLocaleString()}</strong>
                </div>
              </div>

              <div style={{ display: 'flex', gap: 8 }}>
                <button type="button" className="btn btn-sm btn-primary" onClick={() => setTab('optimizer')}>
                  Open Budget Optimizer
                </button>
              </div>
            </div>

            <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div className="section-header" style={{ marginBottom: 0 }}>
                <div>
                  <h2>Actual vs Committed vs Predicted Spend</h2>
                  <small>Visual breakdown against your ₹{fin.budget.total_budget.toLocaleString()} ceiling</small>
                </div>
              </div>

              {[
                { label: 'Completed Expenditure (Actual)', val: fin.budget.completed_expenditure, color: '#22c55e' },
                { label: 'Committed Open POs', val: fin.budget.committed_expenditure, color: '#ffb43c' },
                { label: 'Predicted 30d Replenishment Cost', val: fin.predictive.expected_30d_purchase_cost, color: '#3b82f6' },
              ].map(bar => {
                const pct = Math.min(100, Math.round((bar.val / Math.max(1, fin.budget.total_budget)) * 100));
                return (
                  <div key={bar.label} style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                      <span>{bar.label}</span>
                      <strong>₹{bar.val.toLocaleString()} ({pct}%)</strong>
                    </div>
                    <div style={{ height: 8, background: '#1e2b33', borderRadius: 4, overflow: 'hidden' }}>
                      <div style={{ width: `${pct}%`, height: '100%', background: bar.color }} />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <div>
                <h2>Settled Spend, Committed POs &amp; Sales Revenue Over Time</h2>
                <small>Actual completed transactions distinguished cleanly from open PO commitments</small>
              </div>
            </div>
            <FinanceCashflowChart series={fin.cashflow_series ?? []} currency={fin.currency === 'INR' ? '₹' : '$'} height={225} />
          </div>
        </>
      )}

      {tab === 'optimizer' && plan && (
        <>
          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <div>
                <h2>What-If Budget Optimizer (SciPy MILP)</h2>
                <small>Adjust the available purchasing budget below to immediately recalculate the highest-impact restock mix</small>
              </div>
              <button type="button" className="btn btn-sm btn-primary" onClick={() => setConfirmStagePlan(true)}>
                <Play size={13} /> Prepare Approved Drafts via SupplyFlow
              </button>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: 14, flexWrap: 'wrap' }}>
              <span style={{ fontSize: 12, color: '#8fa2ad' }}>Simulated Budget:</span>
              <input
                type="range"
                min={5000}
                max={300000}
                step={2500}
                value={simBudget}
                onChange={e => void recalcOptimizer(Number(e.target.value))}
                style={{ flex: 1, minWidth: 220 }}
              />
              <input
                type="number"
                min={1000}
                max={5000000}
                step={1000}
                value={simBudget}
                onChange={e => void recalcOptimizer(Math.max(1000, Number(e.target.value)))}
                style={{ width: 120 }}
              />
              <button type="button" className="btn btn-sm" onClick={() => void recalcOptimizer(fin.budget.available_budget)}>
                <RefreshCw size={12} /> Reset to Live Budget (₹{fin.budget.available_budget.toLocaleString()})
              </button>
            </div>

            <div className="kpi-row-4">
              <div className="kpi-box">
                <span className="kpi-label">Optimized Spend</span>
                <span className="kpi-value" style={{ color: '#ffb43c' }}>₹{plan.total_recommended_cost.toLocaleString()}</span>
                <span className="kpi-sub">Remaining: ₹{plan.remaining_budget.toLocaleString()}</span>
              </div>
              <div className="kpi-box">
                <span className="kpi-label">Margin Protected</span>
                <span className="kpi-value" style={{ color: '#4ade80' }}>₹{plan.expected_profit_protected.toLocaleString()}</span>
                <span className="kpi-sub">{plan.recommended_items.length} SKU(s) funded</span>
              </div>
              <div className="kpi-box">
                <span className="kpi-label">MILP vs Fixed Threshold</span>
                <span className="kpi-value" style={{ fontSize: 18 }}>
                  {plan.comparison_vs_fixed_threshold.shortage_risk_covered_pct}% vs {plan.comparison_vs_fixed_threshold.fixed_shortage_risk_covered_pct}%
                </span>
                <span className="kpi-sub">Shortage risk covered under budget</span>
              </div>
              <div className="kpi-box">
                <span className="kpi-label">Deferred SKUs</span>
                <span className="kpi-value">{plan.deferred_items.length}</span>
                <span className="kpi-sub">Unconstrained need: ₹{plan.unconstrained_needed_cost.toLocaleString()}</span>
              </div>
            </div>
          </div>

          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <div>
                <h2>Prioritized Budget Allocation</h2>
                <small>How SciPy MILP splits ₹{plan.budget_limit.toLocaleString()} across highest-urgency and highest-margin SKUs</small>
              </div>
            </div>
            <BudgetAllocationChart
              items={plan.recommended_items}
              budgetLimit={plan.budget_limit}
              remainingBudget={plan.remaining_budget}
              deferredCost={plan.deferred_items.reduce((acc, d) => acc + d.estimated_cost, 0)}
              currency={fin.currency === 'INR' ? '₹' : '$'}
            />
          </div>

          {strategyReport && (
            <div className="panel table-wrap">
              <div className="section-header">
                <div>
                  <h2>Controlled 3-Strategy Purchasing Backtest ({strategyReport.days} Days)</h2>
                  <small>{strategyReport.provenance_note}</small>
                </div>
                <span className="badge badge-grey">Budget Cap ₹{strategyReport.cycle_budget.toLocaleString()} / cycle</span>
              </div>
              <table>
                <thead>
                  <tr>
                    <th>Strategy</th>
                    <th>Stockouts</th>
                    <th>Unmet Demand</th>
                    <th>Availability</th>
                    <th>Spend</th>
                    <th>Avg Excess Units</th>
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
                      <td className="num">{s.avg_excess_inventory_units}</td>
                      <td className="num">₹{s.simulated_realized_profit.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="grid-2">
            <div className="panel table-wrap">
              <div className="section-header">
                <h2>Prioritized Purchases ({plan.recommended_items.length})</h2>
                <small>Selected to maximize risk reduction &amp; profit</small>
              </div>
              <table>
                <thead>
                  <tr><th>Product</th><th>Order Qty</th><th>Cost</th><th>Risk</th><th>Reasoning</th></tr>
                </thead>
                <tbody>
                  {plan.recommended_items.map(it => (
                    <tr key={`${it.warehouse_id}-${it.product_id}`}>
                      <td><strong>{it.sku}</strong><div style={{ fontSize: 11, color: '#8fa2ad' }}>{it.product_name}</div></td>
                      <td><strong>{it.optimized_qty}</strong> <span style={{ color: '#8fa2ad' }}>/ {it.desired_qty}</span></td>
                      <td>₹{it.estimated_cost.toLocaleString()}</td>
                      <td><span className="badge badge-red">{it.stockout_probability}%</span></td>
                      <td style={{ fontSize: 11, color: '#a8b7c0' }}>{it.priority_reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="panel table-wrap">
              <div className="section-header">
                <h2>Deferred Purchases ({plan.deferred_items.length})</h2>
                <small>Held back to stay within ₹{plan.budget_limit.toLocaleString()} budget</small>
              </div>
              <table>
                <thead>
                  <tr><th>Product</th><th>Needed</th><th>Est. Cost</th><th>Reason Deferred</th></tr>
                </thead>
                <tbody>
                  {plan.deferred_items.length === 0 ? (
                    <tr><td colSpan={4} className="empty-state">All needed items fit inside this budget!</td></tr>
                  ) : (
                    plan.deferred_items.map(it => (
                      <tr key={it.product_id}>
                        <td><strong>{it.sku}</strong><div style={{ fontSize: 11, color: '#8fa2ad' }}>{it.product_name}</div></td>
                        <td>{it.desired_qty}</td>
                        <td>₹{it.estimated_cost.toLocaleString()}</td>
                        <td style={{ fontSize: 11, color: '#8fa2ad' }}>{it.defer_reason}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {tab === 'ledger' && (
        <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="section-header" style={{ marginBottom: 0 }}>
            <h2>Financial Transaction History</h2>
            <div style={{ display: 'flex', gap: 8 }}>
              <a className="btn btn-sm" href="/api/finance/export.csv" download="supplyos_finance_ledger.csv">
                <Download size={13} /> Export CSV
              </a>
              <label className="btn btn-sm" style={{ cursor: 'pointer' }}>
                <Upload size={13} /> Import CSV
                <input
                  type="file"
                  accept=".csv"
                  style={{ display: 'none' }}
                  onChange={e => {
                    const f = e.target.files?.[0];
                    if (f) void handleCsvUpload(f);
                    e.target.value = '';
                  }}
                />
              </label>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Date</th><th>Type</th><th>Status</th><th>Amount</th><th>Reference</th><th>Description</th></tr>
              </thead>
              <tbody>
                {transactions.map(t => (
                  <tr key={t.id}>
                    <td>{t.tx_date}</td>
                    <td style={{ textTransform: 'capitalize' }}>{t.tx_type.replace('_', ' ')}</td>
                    <td><span className={`badge ${t.status === 'completed' ? 'badge-green' : t.status === 'committed' ? 'badge-yellow' : 'badge-grey'}`}>{t.status}</span></td>
                    <td style={{ fontWeight: 650, color: t.tx_type === 'sales_revenue' ? '#4ade80' : '#e2e8ec' }}>
                      {t.tx_type === 'sales_revenue' ? '+' : '-'}₹{t.amount.toLocaleString()}
                    </td>
                    <td>{t.reference}</td>
                    <td style={{ color: '#8fa2ad' }}>{t.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'profitability' && (
        <div className="panel table-wrap">
          <div className="section-header">
            <h2>Product Valuation &amp; Margin Report</h2>
            <small>Unit cost vs selling price and stock value on hand</small>
          </div>
          <table>
            <thead>
              <tr><th>SKU / Product</th><th>Cost Price</th><th>Selling Price</th><th>Unit Margin</th><th>Stock Units</th><th>Cost Value</th><th>Retail Value</th></tr>
            </thead>
            <tbody>
              {profitRows.map(r => (
                <tr key={r.sku}>
                  <td><strong>{r.sku}</strong> · {r.name}</td>
                  <td>₹{r.unit_cost}</td>
                  <td>₹{r.selling_price}</td>
                  <td style={{ color: '#4ade80' }}>₹{r.unit_margin} ({r.margin_pct}%)</td>
                  <td>{r.stock_units}</td>
                  <td>₹{r.stock_cost_value.toLocaleString()}</td>
                  <td>₹{r.stock_retail_value.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {showBudgetModal && (
        <div className="modal-backdrop">
          <form className="modal-card" onSubmit={handleSaveBudget}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <h2>Configure Active Purchasing Budget</h2>
              <button type="button" className="btn btn-sm" onClick={() => setShowBudgetModal(false)}>Cancel</button>
            </div>
            <label className="field">
              Budget Name
              <input required value={budgetForm.name} onChange={e => setBudgetForm({ ...budgetForm, name: e.target.value })} />
            </label>
            <label className="field">
              Total Purchasing Budget (₹)
              <input type="number" min={1000} step={500} required value={budgetForm.total_budget} onChange={e => setBudgetForm({ ...budgetForm, total_budget: Number(e.target.value) })} />
            </label>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="submit" className="btn btn-primary">Save Budget</button>
            </div>
          </form>
        </div>
      )}

      {showTxModal && (
        <div className="modal-backdrop">
          <form className="modal-card" onSubmit={handleCreateTx}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <h2>Record Financial Transaction</h2>
              <button type="button" className="btn btn-sm" onClick={() => setShowTxModal(false)}>Cancel</button>
            </div>
            <div className="form-grid">
              <label className="field">
                Type
                <select value={txForm.tx_type} onChange={e => setTxForm({ ...txForm, tx_type: e.target.value })}>
                  <option value="operating_expense">Operating Expense</option>
                  <option value="purchase_expense">Purchase Expense</option>
                  <option value="sales_revenue">Sales Revenue</option>
                </select>
              </label>
              <label className="field">
                Amount (₹)
                <input type="number" min={1} required value={txForm.amount} onChange={e => setTxForm({ ...txForm, amount: Number(e.target.value) })} />
              </label>
              <label className="field field-full">
                Description
                <input required value={txForm.description} onChange={e => setTxForm({ ...txForm, description: e.target.value })} placeholder="e.g. Freight charges or counter sale" />
              </label>
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button type="submit" className="btn btn-primary">Save Transaction</button>
            </div>
          </form>
        </div>
      )}

      {confirmStagePlan && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <div className="section-header" style={{ marginBottom: 0 }}>
              <h2>Stage Optimized Purchase Plan?</h2>
              <button type="button" className="btn btn-sm" onClick={() => setConfirmStagePlan(false)}>Cancel</button>
            </div>
            <div className="notice-banner notice-warn">
              This will run the <strong>Intelligent Replenishment</strong> workflow and create Purchase Order Drafts for your approval. No money is committed until a manager clicks Approve.
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn" onClick={() => setConfirmStagePlan(false)}>Cancel</button>
              <button type="button" className="btn btn-primary" onClick={() => void handleStageOptimizedDrafts()}>
                Run Workflow &amp; Stage Drafts
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
