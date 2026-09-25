import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  addEdge,
  Background,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Connection,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  Bot,
  Brain,
  Check,
  Clock,
  Copy,
  Crosshair,
  GitBranch,
  LayoutGrid,
  Maximize2,
  Minimize2,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Save,
  ShieldCheck,
  Sliders,
  Square,
  Trash2,
  X,
  Zap,
} from 'lucide-react';
import { api } from '../api/client';
import type {
  ApprovalRequestItem,
  AutopilotConfig,
  AutopilotOverview,
  WorkflowDef,
  WorkflowExecution,
} from '../api/types';
import { useSupplyStore } from '../store/supplyStore';

const CAT_COLORS: Record<string, string> = {
  triggers: '#ffb43c',
  intelligence: '#3b82f6',
  logic: '#a855f7',
  optimization: '#14b8a6',
  actions: '#22c55e',
  approval: '#f43f5e',
};

function CategoryIcon({ category, size = 14 }: { category: string; size?: number }) {
  const color = CAT_COLORS[category] ?? '#94a3b8';
  switch (category) {
    case 'triggers':
      return <Clock size={size} color={color} />;
    case 'intelligence':
      return <Brain size={size} color={color} />;
    case 'logic':
      return <GitBranch size={size} color={color} />;
    case 'optimization':
      return <Sliders size={size} color={color} />;
    case 'approval':
      return <ShieldCheck size={size} color={color} />;
    default:
      return <Zap size={size} color={color} />;
  }
}

