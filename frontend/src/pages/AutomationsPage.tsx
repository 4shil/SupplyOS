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
  triggers: '#2e6f00',
  intelligence: '#3b82f6',
  logic: '#a855f7',
  optimization: '#14b8a6',
  actions: '#22c55e',
  approval: '#f43f5e',
};

function CategoryIcon({ category, size = 14 }: { category: string; size?: number }) {
  const color = CAT_COLORS[category] ?? '#5a6b54';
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

interface FlowNodeData extends Record<string, unknown> {
  label: string;
  nodeType: string;
  category: string;
  config: Record<string, unknown>;
  execStatus?: string;
  execSummary?: string;
  execDurationMs?: number;
}

function SupplyFlowNode({ data, selected }: NodeProps<Node<FlowNodeData>>) {
  const accent = CAT_COLORS[data.category] ?? '#64748b';
  const stColor =
    data.execStatus === 'completed'
      ? '#1d6f1d'
      : data.execStatus === 'waiting_approval'
        ? '#9a6700'
        : data.execStatus === 'paused'
          ? '#1565c0'
          : data.execStatus === 'failed' || data.execStatus === 'cancelled'
            ? '#c62828'
            : data.execStatus === 'skipped'
              ? '#64748b'
              : undefined;

  return (
    <div
      style={{
        width: 244,
        minWidth: 244,
        boxSizing: 'border-box',
        background: '#ffffff',
        border: `1.5px solid ${selected ? '#2e6f00' : stColor ? `${stColor}88` : '#c2ceba'}`,
        borderTop: `3.5px solid ${accent}`,
        borderRadius: 12,
        padding: '10px 12px',
        color: '#163300',
        boxShadow: selected ? '0 0 0 3px #9fe87088' : '0 6px 16px rgba(14, 15, 12, 0.08)',
      }}
    >
      <Handle type="target" position={Position.Left} style={{ background: accent, width: 9, height: 9 }} />
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6, marginBottom: 5 }}>
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.07em', color: accent, fontWeight: 700 }}>
          <CategoryIcon category={data.category} size={13} />
          {data.category}
        </span>
        {data.execStatus && (
          <span
            style={{
              fontSize: 9.5,
              fontWeight: 700,
              color: stColor,
              background: `${stColor}1a`,
              border: `1px solid ${stColor}44`,
              borderRadius: 999,
              padding: '1px 6px',
              textTransform: 'uppercase',
            }}
          >
            {data.execStatus.replace('_', ' ')}
          </span>
        )}
      </div>
      <div style={{ fontSize: 13, fontWeight: 650, lineHeight: 1.3 }}>{data.label}</div>
      {data.execSummary && (
        <div
          style={{
            fontSize: 10.5,
            color: '#4b5e42',
            marginTop: 6,
            lineHeight: 1.35,
            wordBreak: 'break-word',
            display: '-webkit-box',
            WebkitLineClamp: 3,
            WebkitBoxOrient: 'vertical',
            overflow: 'hidden',
          }}
        >
          {data.execSummary}
        </div>
      )}
      <Handle type="source" position={Position.Right} style={{ background: accent, width: 9, height: 9 }} />
    </div>
  );
}

const NODE_TYPES = { supplyNode: SupplyFlowNode };

function inferCategory(nodeType: string): string {
  if (nodeType.startsWith('trigger_')) return 'triggers';
  if (nodeType.startsWith('intel_')) return 'intelligence';
  if (nodeType.startsWith('logic_')) return 'logic';
  if (nodeType.startsWith('opt_')) return 'optimization';
  if (nodeType.startsWith('approval_')) return 'approval';
  return 'actions';
}

const OBJECTIVE_OPTIONS: {
  id: AutopilotConfig['objective'];
  title: string;
  desc: string;
}[] = [
  {
    id: 'prevent_stockouts',
    title: 'Prevent Stockouts First',
    desc: 'Prioritize urgent SKUs predicted to run dry before considering cash holdback.',
  },
  {
    id: 'balanced',
    title: 'Balance Stock & Cash',
    desc: 'Protect key products while staying comfortably inside cycle spending limits.',
  },
  {
    id: 'conserve_cash',
    title: 'Protect Cash & Cut Overstock',
    desc: 'Favor warehouse transfers and defer lower-urgency replenishment.',
  },
];

const CRON_PRESETS = [
  { label: 'Manual / Event Only', value: '' },
  { label: 'Daily at 08:00 AM (0 8 * * *)', value: '0 8 * * *' },
  { label: 'Every 6 Hours (0 */6 * * *)', value: '0 */6 * * *' },
  { label: 'Every Hour (0 * * * *)', value: '0 * * * *' },
  { label: 'Weekly Monday 08:00 (0 8 * * 1)', value: '0 8 * * 1' },
];

function CanvasViewportControls({ selectedNode }: { selectedNode: Node<FlowNodeData> | null }) {
  const { fitView, setCenter } = useReactFlow();
  return (
    <div style={{ display: 'flex', gap: 6 }}>
      <button type="button" className="btn btn-sm" onClick={() => fitView({ padding: 0.18, duration: 300 })} title="Zoom to fit graph">
        <Maximize2 size={12} /> Fit
      </button>
      {selectedNode && (
        <button
          type="button"
          className="btn btn-sm"
          onClick={() => setCenter(selectedNode.position.x + 122, selectedNode.position.y + 55, { zoom: 1.05, duration: 300 })}
          title="Center on selected node"
        >
          <Crosshair size={12} /> Focus
        </button>
      )}
    </div>
  );
}

function AutomationsPageInner() {
  const { dataVersion, bumpDataVersion } = useSupplyStore();

  const [tab, setTab] = useState<'autopilot' | 'templates' | 'approvals' | 'editor'>('autopilot');
  const [workflows, setWorkflows] = useState<WorkflowDef[]>([]);
  const [catalog, setCatalog] = useState<{ type: string; category: string; label: string; description: string }[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRequestItem[]>([]);
  const [executions, setExecutions] = useState<WorkflowExecution[]>([]);
  const [autopilot, setAutopilot] = useState<AutopilotOverview | null>(null);
  const [policyDraft, setPolicyDraft] = useState<{
    enabled: boolean;
    objective: AutopilotConfig['objective'];
    max_cycle_budget: string;
    interval_minutes: string;
  }>({
    enabled: true,
    objective: 'balanced',
    max_cycle_budget: '55000',
    interval_minutes: '60',
  });

  const [selectedWfId, setSelectedWfId] = useState<number | null>(null);
  const [wfName, setWfName] = useState('');
  const [wfDesc, setWfDesc] = useState('');
  const [wfCron, setWfCron] = useState('');
  const [paletteSearch, setPaletteSearch] = useState('');
  const [activeExecution, setActiveExecution] = useState<WorkflowExecution | null>(null);
  const [running, setRunning] = useState(false);
  const [runningAutopilot, setRunningAutopilot] = useState(false);
  const [banner, setBanner] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);

  const [isFullscreen, setIsFullscreen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(true);
  const [inspectorOpen, setInspectorOpen] = useState(true);

  const [nodes, setNodes, onNodesChange] = useNodesState<Node<FlowNodeData>>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);

  const loadWorkflowIntoCanvas = useCallback(
    (wf: WorkflowDef, exec?: WorkflowExecution | null) => {
      setSelectedWfId(wf.id);
      setWfName(wf.name);
      setWfDesc(wf.description);
      setWfCron(wf.schedule_cron ?? '');
      setSelectedNodeId(null);
      setSelectedEdgeId(null);

      const logMap = new Map(exec?.node_logs.map((l) => [l.node_id, l]) ?? []);
      const mappedNodes: Node<FlowNodeData>[] = wf.nodes.map((n) => {
        const log = logMap.get(n.id);
        return {
          id: n.id,
          type: 'supplyNode',
          position: n.position ?? { x: 80, y: 120 },
          data: {
            label: n.label,
            nodeType: n.type,
            category: inferCategory(n.type),
            config: n.config ?? {},
            execStatus: log?.status,
            execSummary: log?.output_summary,
            execDurationMs: log?.duration_ms,
          },
        };
      });

      const isActiveRun = exec && (exec.status === 'running' || exec.status === 'waiting_approval' || exec.status === 'completed');
      const mappedEdges: Edge[] = wf.edges.map((e) => {
        const stroke =
          e.condition === 'true'
            ? '#1d6f1d'
            : e.condition === 'false'
              ? '#c62828'
              : isActiveRun
                ? '#2e6f00'
                : '#4a5f6d';
        return {
          id: e.id,
          source: e.source,
          target: e.target,
          type: 'smoothstep',
          label: e.label ?? (e.condition ? (e.condition === 'true' ? 'Yes' : 'No') : undefined),
          animated: Boolean(isActiveRun),
          markerEnd: { type: MarkerType.ArrowClosed, color: stroke },
          style: { stroke, strokeWidth: 2 },
          labelStyle: { fill: '#163300', fontSize: 10, fontWeight: 700 },
          labelBgStyle: { fill: '#ffffff', fillOpacity: 0.9 },
          data: { condition: e.condition },
        };
      });

      setNodes(mappedNodes);
      setEdges(mappedEdges);
    },
    [setNodes, setEdges],
  );

  const loadAll = async () => {
    try {
      const [wfs, cat, apps, execs, ap] = await Promise.all([
        api.getWorkflows(),
        api.getNodeCatalog(),
        api.getApprovals('all'),
        api.getExecutions(),
        api.getAutopilot(),
      ]);
      setWorkflows(wfs);
      setCatalog(cat);
      setApprovals(apps);
      setExecutions(execs);
      setAutopilot(ap);
      setPolicyDraft({
        enabled: ap.config.enabled,
        objective: ap.config.objective,
        max_cycle_budget: String(ap.config.max_cycle_budget),
        interval_minutes: String(ap.config.interval_minutes),
      });

      const target = wfs.find((w) => w.id === selectedWfId) ?? wfs[0];
      if (target) {
        const lastExec = execs.find((e) => e.workflow_id === target.id) ?? null;
        setActiveExecution(lastExec);
        loadWorkflowIntoCanvas(target, lastExec);
      }
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Failed to load automations' });
    }
  };

  useEffect(() => {
    void loadAll();
  }, [dataVersion]);

  const onConnect = useCallback(
    (conn: Connection) =>
      setEdges((eds) =>
        addEdge(
          {
            ...conn,
            type: 'smoothstep',
            animated: true,
            markerEnd: { type: MarkerType.ArrowClosed, color: '#2e6f00' },
            style: { stroke: '#2e6f00', strokeWidth: 2 },
          },
          eds,
        ),
      ),
    [setEdges],
  );

  const addNodeToCanvas = (item: { type: string; category: string; label: string }, pos?: { x: number; y: number }) => {
    const id = `n_${Date.now().toString(36).slice(-5)}`;
    const nextPos = pos ?? { x: 90 + nodes.length * 70, y: 110 + (nodes.length % 3) * 95 };
    setNodes((nds) => [
      ...nds,
      {
        id,
        type: 'supplyNode',
        position: nextPos,
        data: { label: item.label, nodeType: item.type, category: item.category, config: {} },
      },
    ]);
    setSelectedNodeId(id);
    setSelectedEdgeId(null);
    setInspectorOpen(true);
  };

  const autoArrangeDag = () => {
    const indeg = new Map<string, number>();
    const adj = new Map<string, string[]>();
    nodes.forEach((n) => {
      indeg.set(n.id, 0);
      adj.set(n.id, []);
    });
    edges.forEach((e) => {
      if (adj.has(e.source) && indeg.has(e.target)) {
        adj.get(e.source)!.push(e.target);
        indeg.set(e.target, (indeg.get(e.target) ?? 0) + 1);
      }
    });
    const layers = new Map<string, number>();
    const q = [...nodes.filter((n) => (indeg.get(n.id) ?? 0) === 0).map((n) => n.id)];
    q.forEach((id) => layers.set(id, 0));
    while (q.length) {
      const cur = q.shift()!;
      const curL = layers.get(cur) ?? 0;
      for (const nxt of adj.get(cur) ?? []) {
        layers.set(nxt, Math.max(layers.get(nxt) ?? 0, curL + 1));
        indeg.set(nxt, (indeg.get(nxt) ?? 1) - 1);
        if ((indeg.get(nxt) ?? 0) <= 0) q.push(nxt);
      }
    }
    const perLayer = new Map<number, number>();
    setNodes((nds) =>
      nds.map((n) => {
        const l = layers.get(n.id) ?? 0;
        const row = perLayer.get(l) ?? 0;
        perLayer.set(l, row + 1);
        const col = l % 4;
        const band = Math.floor(l / 4);
        return { ...n, position: { x: 40 + col * 300, y: 40 + band * 195 + row * 135 } };
      }),
    );
  };

  const serializeGraph = () => ({
    name: wfName.trim() || 'Untitled Automation',
    description: wfDesc.trim(),
    schedule_cron: wfCron.trim() || null,
    trigger_type:
      wfCron.trim()
        ? 'schedule'
        : nodes.find((n) => n.data.nodeType.startsWith('trigger_'))?.data.nodeType.replace('trigger_', '') ?? 'manual',
    nodes: nodes.map((n) => ({
      id: n.id,
      type: n.data.nodeType,
      label: n.data.label,
      position: n.position,
      config: n.data.config ?? {},
    })),
    edges: edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      label: typeof e.label === 'string' ? e.label : undefined,
      condition: (e.data as { condition?: string } | undefined)?.condition,
    })),
  });

  const handleSaveWorkflow = async () => {
    try {
      const payload = serializeGraph();
      if (selectedWfId) {
        await api.updateWorkflow(selectedWfId, payload);
        setBanner({ kind: 'ok', text: `Saved workflow "${payload.name}".` });
      } else {
        const created = await api.createWorkflow(payload);
        setSelectedWfId(created.id);
        setBanner({ kind: 'ok', text: `Created workflow "${created.name}".` });
      }
      await loadAll();
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Validation failed' });
    }
  };

  const handleRunWorkflow = async (wfId: number) => {
    setRunning(true);
    setBanner(null);
    try {
      const exec = await api.executeWorkflow(wfId, 'manual');
      setActiveExecution(exec);
      const wf = workflows.find((w) => w.id === wfId);
      if (wf) loadWorkflowIntoCanvas(wf, exec);
      setBanner({
        kind: exec.status === 'failed' ? 'err' : 'ok',
        text: `[${exec.workflow_name}] ${exec.summary}`,
      });
      bumpDataVersion();
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Execution failed' });
    } finally {
      setRunning(false);
    }
  };

  const handleExecutionAction = async (execId: number, action: 'pause' | 'resume' | 'cancel') => {
    try {
      const updated =
        action === 'pause'
          ? await api.pauseExecution(execId)
          : action === 'resume'
            ? await api.resumeExecution(execId)
            : await api.cancelExecution(execId);
      setActiveExecution(updated);
      const wf = workflows.find((w) => w.id === updated.workflow_id);
      if (wf) loadWorkflowIntoCanvas(wf, updated);
      setBanner({ kind: 'ok', text: `Execution #${execId}: ${updated.summary}` });
      bumpDataVersion();
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Execution action failed' });
    }
  };

  const handleDecision = async (approvalId: number, approve: boolean) => {
    try {
      const res = await api.decideApproval(approvalId, approve);
      setBanner({ kind: 'ok', text: `${res.status === 'approved' ? 'Approved' : 'Rejected'}: ${res.title}` });
      bumpDataVersion();
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Decision failed' });
    }
  };

  const handleToggleAutopilot = async () => {
    const next = !policyDraft.enabled;
    setPolicyDraft((d) => ({ ...d, enabled: next }));
    try {
      await api.updateAutopilotConfig({ enabled: next });
      setBanner({ kind: 'ok', text: next ? 'SupplyOS Autopilot enabled.' : 'SupplyOS Autopilot paused.' });
      bumpDataVersion();
    } catch (err) {
      setPolicyDraft((d) => ({ ...d, enabled: !next }));
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Failed to toggle Autopilot' });
    }
  };

  const handleSaveAutopilotPolicy = async () => {
    const budget = Number(policyDraft.max_cycle_budget);
    const interval = Number(policyDraft.interval_minutes);
    if (!Number.isFinite(budget) || budget < 0 || !Number.isFinite(interval) || interval < 5) {
      setBanner({ kind: 'err', text: 'Enter a valid non-negative cycle budget and interval >= 5 minutes.' });
      return;
    }
    try {
      await api.updateAutopilotConfig({
        enabled: policyDraft.enabled,
        objective: policyDraft.objective,
        max_cycle_budget: budget,
        interval_minutes: interval,
      });
      setBanner({ kind: 'ok', text: 'Autopilot objectives and guardrails updated.' });
      bumpDataVersion();
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Failed to update Autopilot policy' });
    }
  };

  const handleRunAutopilotNow = async () => {
    setRunningAutopilot(true);
    try {
      const res = await api.runAutopilot();
      setBanner({
        kind: 'ok',
        text: `Autopilot scan complete: ${res.decisions_created} recommendation(s) staged across ${res.at_risk_skus} at-risk SKUs (Confidence ${res.confidence_pct}%).`,
      });
      bumpDataVersion();
    } catch (err) {
      setBanner({ kind: 'err', text: err instanceof Error ? err.message : 'Autopilot scan failed' });
    } finally {
      setRunningAutopilot(false);
    }
  };

  const updateSelectedNodeConfig = (patch: Record<string, unknown>) => {
    if (!selectedNodeId) return;
    setNodes((nds) =>
      nds.map((n) =>
        n.id === selectedNodeId ? { ...n, data: { ...n.data, config: { ...n.data.config, ...patch } } } : n,
      ),
    );
  };

  const updateSelectedEdgeCondition = (condition: string) => {
    if (!selectedEdgeId) return;
    const stroke = condition === 'true' ? '#1d6f1d' : condition === 'false' ? '#c62828' : '#2e6f00';
    const label = condition === 'true' ? 'Yes' : condition === 'false' ? 'No' : undefined;
    setEdges((eds) =>
      eds.map((e) =>
        e.id === selectedEdgeId
          ? {
              ...e,
              label,
              markerEnd: { type: MarkerType.ArrowClosed, color: stroke },
              style: { stroke, strokeWidth: 2 },
              data: { ...e.data, condition: condition || undefined },
            }
          : e,
      ),
    );
  };

  const selectedNode = useMemo(() => nodes.find((n) => n.id === selectedNodeId) ?? null, [nodes, selectedNodeId]);
  const selectedEdge = useMemo(() => edges.find((e) => e.id === selectedEdgeId) ?? null, [edges, selectedEdgeId]);
  const pendingCount = approvals.filter((a) => a.status === 'pending').length;
  const filteredCatalog = useMemo(() => {
    const q = paletteSearch.trim().toLowerCase();
    if (!q) return catalog;
    return catalog.filter((c) => c.label.toLowerCase().includes(q) || c.category.toLowerCase().includes(q));
  }, [catalog, paletteSearch]);

  const editorGridClass =
    !paletteOpen && !inspectorOpen
      ? 'supplyflow-editor-grid collapsed-both'
      : !paletteOpen
        ? 'supplyflow-editor-grid collapsed-left'
        : !inspectorOpen
          ? 'supplyflow-editor-grid collapsed-right'
          : 'supplyflow-editor-grid';

  return (
    <div className="page-scroll">
      {banner && <div className={`notice-banner ${banner.kind === 'ok' ? 'notice-ok' : 'notice-error'}`}>{banner.text}</div>}

      <div className="panel" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className={`btn btn-sm ${tab === 'autopilot' ? 'btn-primary' : ''}`} onClick={() => setTab('autopilot')}>
            <Bot size={13} /> Autopilot Control
          </button>
          <button type="button" className={`btn btn-sm ${tab === 'templates' ? 'btn-primary' : ''}`} onClick={() => setTab('templates')}>
            Workflows ({workflows.length})
          </button>
          <button type="button" className={`btn btn-sm ${tab === 'approvals' ? 'btn-primary' : ''}`} onClick={() => setTab('approvals')}>
            <ShieldCheck size={13} /> Approvals ({pendingCount})
          </button>
          <button type="button" className={`btn btn-sm ${tab === 'editor' ? 'btn-primary' : ''}`} onClick={() => setTab('editor')}>
            Visual Flow Editor
          </button>
        </div>

        <button
          type="button"
          className="btn btn-sm btn-primary"
          onClick={() => {
            setSelectedWfId(null);
            setWfName('Custom Warehouse Workflow');
            setWfDesc('Custom automated intelligence flow');
            setWfCron('');
            setNodes([
              { id: 'n1', type: 'supplyNode', position: { x: 80, y: 140 }, data: { label: 'Manual Trigger', nodeType: 'trigger_manual', category: 'triggers', config: {} } },
              { id: 'n2', type: 'supplyNode', position: { x: 380, y: 140 }, data: { label: 'Calculate Stockout Risk', nodeType: 'intel_stockout_risk', category: 'intelligence', config: { min_prob: 30 } } },
            ]);
            setEdges([{ id: 'e1-2', source: 'n1', target: 'n2', type: 'smoothstep', animated: true, markerEnd: { type: MarkerType.ArrowClosed, color: '#2e6f00' }, style: { stroke: '#2e6f00', strokeWidth: 2 } }]);
            setTab('editor');
          }}
        >
          <Plus size={13} /> New Workflow
        </button>
      </div>

      {/* AUTOPILOT TAB */}
      {tab === 'autopilot' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <button
                  type="button"
                  aria-label="Toggle SupplyOS Autopilot"
                  className={`switch-pill ${policyDraft.enabled ? 'active' : ''}`}
                  onClick={() => void handleToggleAutopilot()}
                >
                  <span className="switch-thumb" />
                </button>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <strong style={{ fontSize: 15 }}>SupplyOS Autopilot</strong>
                    <span className={`badge ${policyDraft.enabled ? 'badge-green' : 'badge-grey'}`}>
                      {policyDraft.enabled ? 'Active Monitoring' : 'Paused'}
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: '#4b5e42', marginTop: 2 }}>
                    Monitors demand, stockout risk, cash limits, and transfers — preparing PO drafts for your approval.
                  </div>
                </div>
              </div>

              <div style={{ display: 'flex', gap: 8 }}>
                <button type="button" className="btn btn-sm" onClick={() => void handleSaveAutopilotPolicy()}>
                  <Save size={13} /> Save Policy
                </button>
                <button type="button" className="btn btn-sm btn-primary" disabled={runningAutopilot} onClick={() => void handleRunAutopilotNow()}>
                  <Play size={13} /> {runningAutopilot ? 'Scanning...' : 'Run Autopilot Now'}
                </button>
              </div>
            </div>

            {autopilot && (
              <div className="notice-banner" style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, fontSize: 11.5 }}>
                <span>
                  <strong>Provenance:</strong> {autopilot.model_provenance}
                </span>
                <span style={{ display: 'flex', gap: 12 }}>
                  <span>
                    Confidence: <strong style={{ color: '#1d6f1d' }}>{autopilot.confidence_pct}%</strong>
                  </span>
                  <span>
                    Mode:{' '}
                    <strong style={{ color: autopilot.fallback_active ? '#9a6700' : '#1d6f1d' }}>
                      {autopilot.fallback_active ? 'Formula Fallback Active' : 'ML + MILP Active'}
                    </strong>
                  </span>
                  {autopilot.config.last_run_at && (
                    <span className="muted">Last check: {new Date(autopilot.config.last_run_at).toLocaleString()}</span>
                  )}
                </span>
              </div>
            )}

            <div className="grid-3">
              {OBJECTIVE_OPTIONS.map((opt) => {
                const selected = policyDraft.objective === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => setPolicyDraft((d) => ({ ...d, objective: opt.id }))}
                    className="rack-item-card"
                    style={{
                      textAlign: 'left',
                      cursor: 'pointer',
                      border: `1.5px solid ${selected ? '#2e6f00' : '#2a3942'}`,
                      background: selected ? 'rgba(255, 180, 60, 0.08)' : undefined,
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                      <strong style={{ fontSize: 13 }}>{opt.title}</strong>
                      {selected && <span className="badge badge-yellow">Selected</span>}
                    </div>
                    <div style={{ fontSize: 11.5, color: '#4b5e42', lineHeight: 1.4 }}>{opt.desc}</div>
                  </button>
                );
              })}
            </div>

            <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', alignItems: 'flex-end' }}>
              <label className="field" style={{ minWidth: 200 }}>
                Max Budget per Cycle (₹)
                <input
                  type="number"
                  min={0}
                  max={100000000}
                  value={policyDraft.max_cycle_budget}
                  onChange={(e) => setPolicyDraft((d) => ({ ...d, max_cycle_budget: e.target.value }))}
                />
              </label>
              <label className="field" style={{ minWidth: 180 }}>
                Check Interval (minutes)
                <input
                  type="number"
                  min={5}
                  max={1440}
                  value={policyDraft.interval_minutes}
                  onChange={(e) => setPolicyDraft((d) => ({ ...d, interval_minutes: e.target.value }))}
                />
              </label>
            </div>
          </div>

          <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="section-header" style={{ marginBottom: 0 }}>
              <div>
                <h2>Autopilot Decision Feed</h2>
                <small>Explainable recommendations generated from SupplyBrain forecasts and budget guardrails</small>
              </div>
            </div>
            {!autopilot || autopilot.decisions.length === 0 ? (
              <div className="empty-state">No Autopilot decisions recorded yet. Click "Run Autopilot Now" to run an operational scan.</div>
            ) : (
              autopilot.decisions.map((dec) => {
                const badgeClass =
                  dec.status === 'executed' || dec.status === 'approved'
                    ? 'badge-green'
                    : dec.status === 'pending_approval' || dec.status === 'advisory'
                      ? 'badge-yellow'
                      : 'badge-grey';
                return (
                  <div key={dec.id} className="task-card task-card-info">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap' }}>
                      <div style={{ flex: 1, minWidth: 260 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                          <strong style={{ fontSize: 13.5 }}>{dec.title}</strong>
                          <span className={`badge ${badgeClass}`}>{dec.status.replace('_', ' ')}</span>
                          <span className="badge badge-grey">Confidence {dec.confidence_pct}%</span>
                          {dec.estimated_cost > 0 && (
                            <span className="badge badge-yellow">Est. ₹{dec.estimated_cost.toLocaleString()}</span>
                          )}
                        </div>
                        <div style={{ fontSize: 12, color: '#2d3f24', marginTop: 5, lineHeight: 1.45 }}>{dec.explanation}</div>
                        <div style={{ fontSize: 11.5, color: '#4b5e42', marginTop: 4 }}>
                          <strong>Expected consequence:</strong> {dec.expected_consequence}
                        </div>
                        <div style={{ fontSize: 10.5, color: '#5c6f53', marginTop: 3 }}>
                          Source: {dec.model_provenance} · {new Date(dec.created_at).toLocaleString()}
                        </div>
                      </div>

                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        {dec.approval_request_id && dec.status === 'pending_approval' && (
                          <>
                            <button
                              type="button"
                              className="btn btn-sm btn-primary"
                              onClick={() => void handleDecision(dec.approval_request_id!, true)}
                            >
                              <Check size={12} /> Approve
                            </button>
                            <button
                              type="button"
                              className="btn btn-sm btn-danger"
                              onClick={() => void handleDecision(dec.approval_request_id!, false)}
                            >
                              <X size={12} /> Reject
                            </button>
                          </>
                        )}
                        {(dec.status === 'advisory' || dec.status === 'pending_approval') && (
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={async () => {
                              await api.dismissAutopilotDecision(dec.id);
                              await loadAll();
                            }}
                          >
                            Dismiss
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* TEMPLATES / WORKFLOWS TAB */}
      {tab === 'templates' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="grid-2">
            {workflows.map((wf) => (
              <div key={wf.id} className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                  <div>
                    <strong style={{ fontSize: 14 }}>{wf.name}</strong>
                    <div style={{ fontSize: 12, color: '#4b5e42', marginTop: 3 }}>{wf.description}</div>
                    <div style={{ display: 'flex', gap: 6, marginTop: 6, flexWrap: 'wrap' }}>
                      <span className="badge badge-grey">{wf.trigger_type}</span>
                      {wf.schedule_cron && <span className="badge badge-yellow">Cron: {wf.schedule_cron}</span>}
                    </div>
                  </div>
                  <button
                    type="button"
                    aria-label={`Toggle ${wf.name}`}
                    className={`switch-pill ${wf.is_active ? 'active' : ''}`}
                    onClick={async () => {
                      await api.toggleWorkflow(wf.id);
                      await loadAll();
                    }}
                  >
                    <span className="switch-thumb" />
                  </button>
                </div>

                {wf.last_execution && (
                  <div className="notice-banner" style={{ fontSize: 11 }}>
                    <strong>Last Run ({wf.last_execution.status.replace('_', ' ')}):</strong> {wf.last_execution.summary}
                  </div>
                )}

                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 'auto' }}>
                  <button type="button" className="btn btn-sm btn-primary" disabled={running} onClick={() => void handleRunWorkflow(wf.id)}>
                    <Play size={12} /> Run Now
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      const ex = executions.find((e) => e.workflow_id === wf.id) ?? null;
                      setActiveExecution(ex);
                      loadWorkflowIntoCanvas(wf, ex);
                      setTab('editor');
                    }}
                  >
                    Open in Visual Editor
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="panel table-wrap">
            <div className="section-header">
              <h2>Recent Execution History</h2>
              <small>Pause, resume, cancel, or inspect any SupplyFlow run</small>
            </div>
            <table>
              <thead>
                <tr>
                  <th>Workflow</th>
                  <th>Trigger</th>
                  <th>Status</th>
                  <th>Summary</th>
                  <th>Started</th>
                  <th>Controls</th>
                </tr>
              </thead>
              <tbody>
                {executions.slice(0, 12).map((ex) => {
                  const canPause = ex.status === 'running' || ex.status === 'waiting_approval';
                  const canResume = ex.status === 'paused';
                  const canCancel = ex.status === 'running' || ex.status === 'waiting_approval' || ex.status === 'paused';
                  return (
                    <tr key={ex.id}>
                      <td><strong>{ex.workflow_name}</strong></td>
                      <td>{ex.trigger_source}</td>
                      <td>
                        <span
                          className={`badge ${
                            ex.status === 'completed'
                              ? 'badge-green'
                              : ex.status === 'waiting_approval'
                                ? 'badge-yellow'
                                : ex.status === 'paused'
                                  ? 'badge-blue'
                                  : 'badge-red'
                          }`}
                        >
                          {ex.status.replace('_', ' ')}
                        </span>
                      </td>
                      <td style={{ fontSize: 11, color: '#a8b7c0' }}>{ex.summary}</td>
                      <td style={{ color: '#4b5e42', fontSize: 11 }}>{new Date(ex.started_at).toLocaleString()}</td>
                      <td>
                        <div style={{ display: 'flex', gap: 4 }}>
                          {canPause && (
                            <button type="button" className="btn btn-sm" onClick={() => void handleExecutionAction(ex.id, 'pause')} title="Pause">
                              <Pause size={11} />
                            </button>
                          )}
                          {canResume && (
                            <button type="button" className="btn btn-sm btn-primary" onClick={() => void handleExecutionAction(ex.id, 'resume')} title="Resume">
                              <RotateCcw size={11} />
                            </button>
                          )}
                          {canCancel && (
                            <button type="button" className="btn btn-sm btn-danger" onClick={() => void handleExecutionAction(ex.id, 'cancel')} title="Cancel">
                              <Square size={11} />
                            </button>
                          )}
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={() => {
                              const wf = workflows.find((w) => w.id === ex.workflow_id);
                              if (wf) {
                                setActiveExecution(ex);
                                loadWorkflowIntoCanvas(wf, ex);
                                setTab('editor');
                              }
                            }}
                          >
                            Inspect
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* APPROVALS TAB */}
      {tab === 'approvals' && (
        <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="section-header" style={{ marginBottom: 0 }}>
            <div>
              <h2>Human Approval Checkpoints</h2>
              <small>Approving resumes paused SupplyFlow nodes downstream automatically; rejecting halts safely without spending cash</small>
            </div>
          </div>
          {approvals.length === 0 ? (
            <div className="empty-state">No approval requests yet. Run Intelligent Replenishment or Autopilot to stage proposals.</div>
          ) : (
            approvals.map((app) => (
              <div key={app.id} className="rack-item-card">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <strong style={{ fontSize: 14 }}>{app.title}</strong>
                      <span className={`badge ${app.status === 'pending' ? 'badge-yellow' : app.status === 'approved' ? 'badge-green' : 'badge-grey'}`}>
                        {app.status}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: '#4b5e42', marginTop: 4 }}>{app.description}</div>
                    {app.estimated_cost > 0 && (
                      <div style={{ fontSize: 12, color: '#2e6f00', marginTop: 3 }}>
                        Estimated financial commitment: <strong>₹{app.estimated_cost.toLocaleString()}</strong>
                      </div>
                    )}
                  </div>
                  {app.status === 'pending' && (
                    <div style={{ display: 'flex', gap: 8 }}>
                      <button type="button" className="btn btn-sm btn-primary" onClick={() => void handleDecision(app.id, true)}>
                        <Check size={13} /> Approve &amp; Execute
                      </button>
                      <button type="button" className="btn btn-sm btn-danger" onClick={() => void handleDecision(app.id, false)}>
                        <X size={13} /> Reject
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* VISUAL WORKFLOW EDITOR TAB */}
      {tab === 'editor' && (
        <div className={isFullscreen ? 'supplyflow-editor-fullscreen' : undefined} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="panel" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <button type="button" className="btn btn-sm" onClick={() => setPaletteOpen((v) => !v)} title="Toggle node palette">
                {paletteOpen ? <PanelLeftClose size={13} /> : <PanelLeftOpen size={13} />}
              </button>
              <select
                value={selectedWfId ?? ''}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  const wf = workflows.find((w) => w.id === id);
                  if (wf) {
                    const ex = executions.find((x) => x.workflow_id === wf.id) ?? null;
                    setActiveExecution(ex);
                    loadWorkflowIntoCanvas(wf, ex);
                  }
                }}
              >
                {workflows.map((w) => (
                  <option key={w.id} value={w.id}>{w.name}</option>
                ))}
              </select>
              <input value={wfName} onChange={(e) => setWfName(e.target.value)} placeholder="Workflow Name" style={{ minWidth: 190 }} />
            </div>

            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <CanvasViewportControls selectedNode={selectedNode} />
              <button type="button" className="btn btn-sm" onClick={autoArrangeDag}>
                <LayoutGrid size={13} /> Arrange
              </button>
              <button type="button" className="btn btn-sm" onClick={() => void handleSaveWorkflow()}>
                <Save size={13} /> Save
              </button>
              {selectedWfId && (
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={async () => {
                    await api.duplicateWorkflow(selectedWfId);
                    await loadAll();
                  }}
                >
                  <Copy size={13} /> Duplicate
                </button>
              )}
              {selectedWfId && (
                <button type="button" className="btn btn-sm btn-primary" disabled={running} onClick={() => void handleRunWorkflow(selectedWfId)}>
                  <Play size={13} /> {running ? 'Running...' : 'Execute'}
                </button>
              )}
              <button type="button" className="btn btn-sm" onClick={() => setInspectorOpen((v) => !v)} title="Toggle inspector">
                {inspectorOpen ? <PanelRightClose size={13} /> : <PanelRightOpen size={13} />}
              </button>
              <button type="button" className="btn btn-sm" onClick={() => setIsFullscreen((v) => !v)} title="Fullscreen canvas">
                {isFullscreen ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
              </button>
            </div>
          </div>

          <div className={editorGridClass}>
            {/* Left Collapsible Node Palette */}
            {paletteOpen ? (
              <div className="panel" style={{ overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8 }}>
                <strong style={{ fontSize: 12 }}>Node Palette</strong>
                <input
                  type="search"
                  placeholder="Search nodes..."
                  value={paletteSearch}
                  onChange={(e) => setPaletteSearch(e.target.value)}
                />
                <div style={{ fontSize: 10, color: '#4b5e42' }}>Click or drag onto canvas</div>
                {filteredCatalog.map((item) => (
                  <button
                    key={item.type}
                    type="button"
                    draggable
                    onDragStart={(e) => e.dataTransfer.setData('application/supplyflow-node', JSON.stringify(item))}
                    onClick={() => addNodeToCanvas(item)}
                    className="rack-item-card"
                    style={{
                      textAlign: 'left',
                      cursor: 'grab',
                      borderLeft: `3px solid ${CAT_COLORS[item.category] ?? '#64748b'}`,
                      padding: '7px 9px',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 11.5, fontWeight: 650, color: '#163300' }}>
                      <CategoryIcon category={item.category} size={12} />
                      {item.label}
                    </div>
                    <div style={{ fontSize: 10, color: '#4b5e42', marginTop: 2 }}>{item.category}</div>
                  </button>
                ))}
              </div>
            ) : (
              <div />
            )}

            {/* Center React Flow Canvas */}
            <div
              className="panel"
              style={{ padding: 0, overflow: 'hidden' }}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                e.preventDefault();
                const raw = e.dataTransfer.getData('application/supplyflow-node');
                if (!raw) return;
                const item = JSON.parse(raw);
                addNodeToCanvas(item, { x: 260, y: 160 });
              }}
            >
              <ReactFlow
                key={selectedWfId ?? 'custom'}
                nodes={nodes}
                edges={edges}
                nodeTypes={NODE_TYPES}
                onNodesChange={onNodesChange}
                onEdgesChange={onEdgesChange}
                onConnect={onConnect}
                onNodeClick={(_, node) => {
                  setSelectedNodeId(node.id);
                  setSelectedEdgeId(null);
                  setInspectorOpen(true);
                }}
                onEdgeClick={(_, edge) => {
                  setSelectedEdgeId(edge.id);
                  setSelectedNodeId(null);
                  setInspectorOpen(true);
                }}
                fitView
                fitViewOptions={{ padding: 0.16, maxZoom: 1 }}
                minZoom={0.25}
                maxZoom={1.6}
              >
                <Background color="#dfe5da" gap={18} />
                <Controls showInteractive={false} />
                <MiniMap
                  style={{ background: '#f4f7f2', width: 132, height: 84 }}
                  nodeColor={(n) => CAT_COLORS[(n.data as FlowNodeData).category] ?? '#64748b'}
                />
              </ReactFlow>
            </div>

            {/* Right Contextual Inspector (Node or Edge — No Raw JSON) */}
            {inspectorOpen ? (
              <div className="panel" style={{ overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 10 }}>
                <strong style={{ fontSize: 12 }}>Contextual Inspector</strong>
                {selectedEdge ? (
                  <>
                    <span className="badge badge-yellow">Connection Branch</span>
                    <div style={{ fontSize: 11.5, color: '#4b5e42' }}>
                      Configure whether this path runs always or only on conditional branch evaluation.
                    </div>
                    <label className="field">
                      Branch Condition
                      <select
                        value={((selectedEdge.data as { condition?: string } | undefined)?.condition as string) ?? ''}
                        onChange={(e) => updateSelectedEdgeCondition(e.target.value)}
                      >
                        <option value="">Always Continue</option>
                        <option value="true">Condition True (Yes)</option>
                        <option value="false">Condition False (No)</option>
                      </select>
                    </label>
                    <button
                      type="button"
                      className="btn btn-sm btn-danger"
                      onClick={() => {
                        setEdges((eds) => eds.filter((e) => e.id !== selectedEdge.id));
                        setSelectedEdgeId(null);
                      }}
                    >
                      <Trash2 size={12} /> Remove Connection
                    </button>
                  </>
                ) : !selectedNode ? (
                  <>
                    <div style={{ fontSize: 11.5, color: '#4b5e42' }}>
                      Select any node or edge on the canvas to configure options visually or inspect live outputs.
                    </div>
                    <label className="field">
                      Schedule Preset
                      <select value={CRON_PRESETS.some((p) => p.value === wfCron) ? wfCron : '__custom__'} onChange={(e) => e.target.value !== '__custom__' && setWfCron(e.target.value)}>
                        {CRON_PRESETS.map((p) => (
                          <option key={p.label} value={p.value}>{p.label}</option>
                        ))}
                        {!CRON_PRESETS.some((p) => p.value === wfCron) && <option value="__custom__">Custom Cron ({wfCron})</option>}
                      </select>
                    </label>
                    <label className="field">
                      Cron Expression
                      <input value={wfCron} onChange={(e) => setWfCron(e.target.value)} placeholder="e.g. 0 8 * * *" />
                    </label>
                  </>
                ) : (
                  <>
                    <span className="badge badge-yellow">{selectedNode.data.category}</span>
                    <label className="field">
                      Node Label
                      <input
                        value={selectedNode.data.label}
                        onChange={(e) =>
                          setNodes((nds) =>
                            nds.map((n) => (n.id === selectedNode.id ? { ...n, data: { ...n.data, label: e.target.value } } : n)),
                          )
                        }
                      />
                    </label>

                    {selectedNode.data.nodeType === 'trigger_schedule' && (
                      <label className="field">
                        Run Schedule (Workflow Cron)
                        <select
                          value={CRON_PRESETS.some((p) => p.value === wfCron) ? wfCron : '__custom__'}
                          onChange={(e) => e.target.value !== '__custom__' && setWfCron(e.target.value)}
                        >
                          {CRON_PRESETS.map((p) => (
                            <option key={p.label} value={p.value}>{p.label}</option>
                          ))}
                          {!CRON_PRESETS.some((p) => p.value === wfCron) && <option value="__custom__">Custom ({wfCron})</option>}
                        </select>
                      </label>
                    )}

                    {(selectedNode.data.nodeType === 'intel_stockout_risk' ||
                      selectedNode.data.nodeType === 'opt_calculate_replenishment' ||
                      selectedNode.data.nodeType === 'opt_prioritize_critical') && (
                      <label className="field">
                        Minimum Stockout Probability (%)
                        <input
                          type="number"
                          min={5}
                          max={95}
                          value={Number(selectedNode.data.config.min_prob ?? 30)}
                          onChange={(e) => updateSelectedNodeConfig({ min_prob: Number(e.target.value || 30) })}
                        />
                      </label>
                    )}

                    {(selectedNode.data.nodeType === 'logic_if_else' || selectedNode.data.nodeType === 'logic_compare_values') && (
                      <>
                        <label className="field">
                          Metric to Check
                          <select
                            value={String(selectedNode.data.config.field ?? 'budget_shortfall')}
                            onChange={(e) => updateSelectedNodeConfig({ field: e.target.value })}
                          >
                            <option value="budget_shortfall">Predicted Budget Shortfall (₹)</option>
                            <option value="available_budget">Available Budget (₹)</option>
                            <option value="expected_30d_cost">Expected 30-Day Purchasing (₹)</option>
                            <option value="critical_count">Critical Stockout Count</option>
                            <option value="anomaly_count">Flagged Anomaly Count</option>
                            <option value="growing_count">Fast-Growing SKUs Count</option>
                          </select>
                        </label>
                        <label className="field">
                          Operator
                          <select
                            value={String(selectedNode.data.config.op ?? '>')}
                            onChange={(e) => updateSelectedNodeConfig({ op: e.target.value })}
                          >
                            <option value=">">Greater than (&gt;)</option>
                            <option value=">=">Greater or equal (&ge;)</option>
                            <option value="<">Less than (&lt;)</option>
                            <option value="==">Equal to (==)</option>
                          </select>
                        </label>
                        <label className="field">
                          Threshold Value
                          <input
                            type="number"
                            value={Number(selectedNode.data.config.value ?? 0)}
                            onChange={(e) => updateSelectedNodeConfig({ value: Number(e.target.value || 0) })}
                          />
                        </label>
                      </>
                    )}

                    {selectedNode.data.nodeType === 'logic_filter_products' && (
                      <label className="field">
                        Filter Shelf Status
                        <select
                          value={String(selectedNode.data.config.rack_color ?? 'blue')}
                          onChange={(e) => updateSelectedNodeConfig({ rack_color: e.target.value })}
                        >
                          <option value="red">Predicted Stockout (Red)</option>
                          <option value="yellow">Approaching Shortage (Yellow)</option>
                          <option value="blue">Overstocked (Blue)</option>
                          <option value="green">Healthy (Green)</option>
                        </select>
                      </label>
                    )}

                    {selectedNode.data.nodeType === 'opt_optimize_budget' && (
                      <label className="field">
                        Cycle Budget Override (₹ optional)
                        <input
                          type="number"
                          value={selectedNode.data.config.budget_limit != null ? Number(selectedNode.data.config.budget_limit) : ''}
                          placeholder="Use active policy budget"
                          onChange={(e) =>
                            updateSelectedNodeConfig({ budget_limit: e.target.value ? Number(e.target.value) : undefined })
                          }
                        />
                      </label>
                    )}

                    {selectedNode.data.execSummary && (
                      <div className="notice-banner" style={{ fontSize: 11 }}>
                        <strong>
                          Node I/O ({selectedNode.data.execStatus}
                          {selectedNode.data.execDurationMs != null ? ` · ${selectedNode.data.execDurationMs}ms` : ''}):
                        </strong>
                        <div style={{ marginTop: 4 }}>{selectedNode.data.execSummary}</div>
                      </div>
                    )}

                    <button
                      type="button"
                      className="btn btn-sm btn-danger"
                      onClick={() => {
                        setNodes((nds) => nds.filter((n) => n.id !== selectedNode.id));
                        setEdges((eds) => eds.filter((e) => e.source !== selectedNode.id && e.target !== selectedNode.id));
                        setSelectedNodeId(null);
                      }}
                    >
                      <Trash2 size={12} /> Remove Node
                    </button>
                  </>
                )}
              </div>
            ) : (
              <div />
            )}
          </div>

          {!isFullscreen && activeExecution && (
            <div className="panel table-wrap">
              <div className="section-header">
                <div>
                  <h2>Execution Timeline — {activeExecution.workflow_name}</h2>
                  <small>{activeExecution.summary}</small>
                </div>
                <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                  <span
                    className={`badge ${
                      activeExecution.status === 'completed'
                        ? 'badge-green'
                        : activeExecution.status === 'waiting_approval'
                          ? 'badge-yellow'
                          : activeExecution.status === 'paused'
                            ? 'badge-blue'
                            : 'badge-red'
                    }`}
                  >
                    {activeExecution.status.replace('_', ' ')}
                  </span>
                  {(activeExecution.status === 'running' || activeExecution.status === 'waiting_approval') && (
                    <button type="button" className="btn btn-sm" onClick={() => void handleExecutionAction(activeExecution.id, 'pause')}>
                      <Pause size={12} /> Pause
                    </button>
                  )}
                  {activeExecution.status === 'paused' && (
                    <button type="button" className="btn btn-sm btn-primary" onClick={() => void handleExecutionAction(activeExecution.id, 'resume')}>
                      <RotateCcw size={12} /> Resume
                    </button>
                  )}
                  {(activeExecution.status === 'running' || activeExecution.status === 'waiting_approval' || activeExecution.status === 'paused') && (
                    <button type="button" className="btn btn-sm btn-danger" onClick={() => void handleExecutionAction(activeExecution.id, 'cancel')}>
                      <Square size={12} /> Cancel
                    </button>
                  )}
                </div>
              </div>
              <table>
                <thead>
                  <tr>
                    <th>Node</th>
                    <th>Category</th>
                    <th>Status</th>
                    <th>Output Summary</th>
                    <th>Latency</th>
                  </tr>
                </thead>
                <tbody>
                  {activeExecution.node_logs.map((l) => (
                    <tr
                      key={l.id}
                      style={{ cursor: 'pointer' }}
                      onClick={() => {
                        setSelectedNodeId(l.node_id);
                        setSelectedEdgeId(null);
                        setInspectorOpen(true);
                      }}
                    >
                      <td><strong>{l.node_label}</strong></td>
                      <td>{l.node_category}</td>
                      <td>{l.status.replace('_', ' ')}</td>
                      <td style={{ fontSize: 11 }}>{l.output_summary}</td>
                      <td className="num">{l.duration_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function AutomationsPage() {
  return (
    <ReactFlowProvider>
      <AutomationsPageInner />
    </ReactFlowProvider>
  );
}
