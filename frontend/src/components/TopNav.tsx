import { MessageSquareCode } from 'lucide-react';
import type { NavTab } from '../api/types';
import { useSupplyStore } from '../store/supplyStore';

const PRIMARY_NAV: { id: NavTab; label: string }[] = [
  { id: 'overview', label: 'Overview' },
  { id: 'warehouse', label: 'Warehouse' },
  { id: 'inventory', label: 'Inventory' },
  { id: 'finance', label: 'Finance' },
  { id: 'automations', label: 'Automations' },
  { id: 'intelligence', label: 'Intelligence' },
];

export function TopNav() {
  const { activeTab, setActiveTab, setShowOnboarding, setShowCopilot } = useSupplyStore();

  return (
    <header className="topnav">
      <div className="topnav-left">
        <button
          type="button"
          className="brand-btn"
          onClick={() => setActiveTab('overview')}
          aria-label="SupplyOS Home"
        >
          <span className="brand-mark" aria-hidden="true">
            ↗
          </span>
          <span className="brand-wordmark">SupplyOS</span>
        </button>

        <nav className="nav-pills" aria-label="Primary navigation">
          {PRIMARY_NAV.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-pill ${active ? 'active' : ''}`}
                onClick={() => setActiveTab(item.id)}
              >
                {item.label}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="topnav-right">
        <button type="button" className="nav-pill" onClick={() => setShowOnboarding(true)}>
          Help
        </button>
        <button type="button" className="btn btn-primary" onClick={() => setShowCopilot(true)}>
          <MessageSquareCode size={15} /> Ask Copilot
        </button>
      </div>
    </header>
  );
}
