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

