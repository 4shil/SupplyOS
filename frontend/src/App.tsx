import { lazy, Suspense, useEffect, useState } from 'react';
import { Lock, MessageSquareCode } from 'lucide-react';
import { api } from './api/client';
import { Sidebar } from './components/Sidebar';
import { QuickActionModals } from './components/QuickActionModals';
import { OnboardingModal } from './components/OnboardingModal';
import { CopilotDrawer } from './components/CopilotDrawer';
import { useSupplyStore } from './store/supplyStore';
import { OverviewPage } from './pages/OverviewPage';

const WarehousePage = lazy(() => import('./pages/WarehousePage').then(m => ({ default: m.WarehousePage })));
const InventoryPage = lazy(() => import('./pages/InventoryPage').then(m => ({ default: m.InventoryPage })));
const FinancePage = lazy(() => import('./pages/FinancePage').then(m => ({ default: m.FinancePage })));
const AutomationsPage = lazy(() => import('./pages/AutomationsPage').then(m => ({ default: m.AutomationsPage })));
const IntelligencePage = lazy(() => import('./pages/IntelligencePage').then(m => ({ default: m.IntelligencePage })));

const TAB_HEADER: Record<string, { title: string; subtitle: string }> = {
  overview: { title: 'Overview', subtitle: 'Daily operational briefing — predictions, prepared actions, and approvals' },
  warehouse: { title: 'Warehouse', subtitle: 'Interactive 3D digital twin with 6 AI visualization modes & 2D fallback' },
  inventory: { title: 'Inventory', subtitle: 'Products, orders, cargo, PO drafts, and suppliers' },
  finance: { title: 'Finance', subtitle: 'SupplyFinance — budgets, ledger, predictive spend & MILP budget optimizer' },
  automations: { title: 'Automations', subtitle: 'SupplyFlow — ready-to-use workflows, approvals & visual editor' },
  intelligence: { title: 'Intelligence', subtitle: 'SupplyBrain — anomaly alerts, scenario simulator & academic evaluation' },
};

export function App() {
  const { activeTab, fetchSystemStatus, setShowCopilot } = useSupplyStore();
  const meta = TAB_HEADER[activeTab] ?? TAB_HEADER.overview;
  const [authChecked, setAuthChecked] = useState(false);
  const [locked, setLocked] = useState(false);
  const [passcode, setPasscode] = useState('');
  const [authErr, setAuthErr] = useState<string | null>(null);

  useEffect(() => {
    void api
      .getAuthStatus()
      .then(st => {
        setLocked(st.auth_required && !st.authenticated);
        setAuthChecked(true);
        if (!st.auth_required || st.authenticated) {
          void fetchSystemStatus();
        }
      })
      .catch(() => {
        setAuthChecked(true);
        void fetchSystemStatus();
      });
  }, [fetchSystemStatus]);

  if (!authChecked) {
    return <div className="app-shell"><div className="empty-state" style={{ margin: 'auto' }}>Connecting to SupplyOS...</div></div>;
  }

  if (locked) {
    return (
      <div className="app-shell" style={{ display: 'grid', placeItems: 'center', padding: 20 }}>
        <form
          className="modal-card"
          style={{ width: 380 }}
          onSubmit={async e => {
            e.preventDefault();
            setAuthErr(null);
            try {
              await api.loginAuth(passcode);
              setLocked(false);
              void fetchSystemStatus();
            } catch (err) {
              setAuthErr(err instanceof Error ? err.message : 'Invalid passcode');
            }
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div className="brand-mark"><Lock size={15} /></div>
            <div>
              <h2 style={{ margin: 0, fontSize: 16 }}>SupplyOS Remote Access</h2>
              <small style={{ color: '#8fa2ad' }}>Passcode required for remote / tunnel sessions</small>
            </div>
          </div>
          {authErr && <div className="notice-banner notice-error">{authErr}</div>}
          <label className="field">
            Access Passcode (from <code>backend/data/.admin_passcode</code>)
            <input type="password" required autoFocus value={passcode} onChange={e => setPasscode(e.target.value)} placeholder="supply-..." />
          </label>
          <button type="submit" className="btn btn-primary">Unlock SupplyOS</button>
        </form>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <Sidebar />
      <main className="workspace">
        <header className="topbar">
          <div className="topbar-title">
            <h1>{meta.title}</h1>
            <span>{meta.subtitle}</span>
          </div>
          <div className="topbar-controls">
            <button type="button" className="btn btn-sm btn-primary" onClick={() => setShowCopilot(true)}>
              <MessageSquareCode size={14} /> Ask Copilot
            </button>
          </div>
        </header>

        {activeTab === 'overview' ? (
          <OverviewPage />
        ) : (
          <Suspense fallback={<div className="empty-state">Loading...</div>}>
            {activeTab === 'warehouse' && <WarehousePage />}
            {activeTab === 'inventory' && <InventoryPage />}
            {activeTab === 'finance' && <FinancePage />}
            {activeTab === 'automations' && <AutomationsPage />}
            {activeTab === 'intelligence' && <IntelligencePage />}
          </Suspense>
        )}
      </main>

      <QuickActionModals />
      <OnboardingModal />
      <CopilotDrawer />
    </div>
  );
}
