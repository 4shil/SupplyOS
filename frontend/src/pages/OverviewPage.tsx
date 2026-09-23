import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  Box,
  Check,
  ChevronDown,
  ChevronUp,
  Minus,
  Play,
  Plus,
  ShieldCheck,
  ShoppingCart,
  Sparkles,
  Wallet,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import type { ActionableRecommendation, DashboardOverview, UpcomingDelivery } from '../api/types';
import { useSupplyStore } from '../store/supplyStore';

const OBJECTIVE_LABELS: Record<string, string> = {
  prevent_stockouts: 'Prevent Stockouts First',
  balanced: 'Balance Stock & Cash',
  conserve_cash: 'Protect Cash & Cut Overstock',
};

