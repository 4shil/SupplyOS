import {
  Box,
  BrainCircuit,
  IndianRupee,
  LayoutDashboard,
  MessageSquareCode,
  Package,
  Sparkles,
  Workflow,
} from 'lucide-react';
import type { NavTab } from '../api/types';
import { useSupplyStore } from '../store/supplyStore';

const PRIMARY_NAV: { id: NavTab; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'warehouse', label: 'Warehouse', icon: Box },
  { id: 'inventory', label: 'Inventory', icon: Package },
  { id: 'finance', label: 'Finance', icon: IndianRupee },
  { id: 'automations', label: 'Automations', icon: Workflow },
  { id: 'intelligence', label: 'Intelligence', icon: BrainCircuit },
];

export function Sidebar() {
  const { activeTab, setActiveTab, systemStatus, setShowOnboarding, setShowCopilot } = useSupplyStore();

  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">S</div>
        <div>
          <div className="brand-title">SupplyOS</div>
          <div className="brand-sub">Warehouse OS 2.0</div>
        </div>
      </div>

      <nav className="nav-list" aria-label="Primary navigation">
        {PRIMARY_NAV.map(item => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              className={`nav-btn ${active ? 'active' : ''}`}
              onClick={() => setActiveTab(item.id)}
            >
              <Icon size={17} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="sidebar-footer">
        {systemStatus?.is_demo_mode && (
          <span className="demo-pill" title="Using built-in demonstration data">
            <Sparkles size={11} />
            Demo Environment
          </span>
        )}
        <button
          type="button"
          className="btn btn-primary btn-sm"
          style={{ width: '100%', justifyContent: 'flex-start' }}
          onClick={() => setShowCopilot(true)}
        >
          <MessageSquareCode size={14} /> AI Copilot
        </button>
        <button
          type="button"
          className="btn btn-sm"
          style={{ width: '100%', justifyContent: 'flex-start' }}
          onClick={() => setShowOnboarding(true)}
        >
          Setup Guide / Demo
        </button>
      </div>
    </aside>
  );
}
