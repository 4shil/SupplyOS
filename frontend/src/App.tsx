import { lazy, Suspense, useEffect, useState } from 'react';
import { Lock } from 'lucide-react';
import { api } from './api/client';
import { TopNav } from './components/TopNav';
import { QuickActionModals } from './components/QuickActionModals';
import { OnboardingModal } from './components/OnboardingModal';
import { CopilotDrawer } from './components/CopilotDrawer';
import { useSupplyStore } from './store/supplyStore';
import { OverviewPage } from './pages/OverviewPage';

const WarehousePage = lazy(() => import('./pages/WarehousePage').then((m) => ({ default: m.WarehousePage })));
const InventoryPage = lazy(() => import('./pages/InventoryPage').then((m) => ({ default: m.InventoryPage })));
const FinancePage = lazy(() => import('./pages/FinancePage').then((m) => ({ default: m.FinancePage })));
const AutomationsPage = lazy(() => import('./pages/AutomationsPage').then((m) => ({ default: m.AutomationsPage })));
const IntelligencePage = lazy(() => import('./pages/IntelligencePage').then((m) => ({ default: m.IntelligencePage })));

export function App() {
  const { activeTab, fetchSystemStatus } = useSupplyStore();
  const [authChecked, setAuthChecked] = useState(false);
  const [locked, setLocked] = useState(false);
  const [passcode, setPasscode] = useState('');
  const [authErr, setAuthErr] = useState<string | null>(null);

  useEffect(() => {
    void api
      .getAuthStatus()
      .then((st) => {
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
    return (
      <div className="app-shell">
        <div className="empty-state" style={{ margin: 'auto' }}>
          Connecting to SupplyOS...
        </div>
      </div>
    );
  }

  if (locked) {
    return (
      <div className="app-shell" style={{ display: 'grid', placeItems: 'center', padding: 20, background: 'var(--bg-subtle)' }}>
        <form
          className="modal-card"
          style={{ width: 400 }}
          onSubmit={async (e) => {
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
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <div className="brand-mark">
              <Lock size={15} />
            </div>
            <div>
              <h2 style={{ margin: 0, fontSize: 18, fontWeight: 800 }}>SupplyOS Remote Access</h2>
              <small style={{ color: 'var(--muted)' }}>Passcode required for remote / tunnel sessions</small>
            </div>
          </div>
          {authErr && <div className="notice-banner notice-error">{authErr}</div>}
          <label className="field">
            Access Passcode (from <code>backend/data/.admin_passcode</code>)
            <input
              type="password"
              required
              autoFocus
              value={passcode}
              onChange={(e) => setPasscode(e.target.value)}
              placeholder="supply-..."
            />
          </label>
          <button type="submit" className="btn btn-primary btn-hero">
            Unlock SupplyOS
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <TopNav />
      <main className="workspace">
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
