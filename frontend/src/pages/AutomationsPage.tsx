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

