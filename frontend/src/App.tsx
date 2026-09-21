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

