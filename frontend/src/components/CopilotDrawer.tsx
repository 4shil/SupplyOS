import { useEffect, useState } from 'react';
import { ArrowRight, Check, Send, X } from 'lucide-react';
import { api } from '../api/client';
import type { CopilotReply, NavTab } from '../api/types';
import { useSupplyStore } from '../store/supplyStore';

interface ChatMsg {
  role: 'user' | 'assistant';
  content: string;
  proposedAction?: CopilotReply['proposed_action'];
  cards?: CopilotReply['cards'];
  navigateTo?: CopilotReply['navigate_to'];
  actionDone?: string;
}

function renderInlineTokens(text: string) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={i} style={{ color: '#163300' }}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={i} style={{ background: '#f2f5f0', border: '1px solid #dfe5da', padding: '1px 5px', borderRadius: 4, fontSize: '0.9em', color: '#163300' }}>{part.slice(1, -1)}</code>;
    }
    return <span key={i}>{part}</span>;
  });
}

function renderFormattedLine(line: string, key: number) {
  const trimmed = line.trim();
  if (trimmed.startsWith('- ') || trimmed.startsWith('• ')) {
    return (
      <div key={key} style={{ display: 'flex', gap: 6, paddingLeft: 6, marginTop: 3 }}>
        <span style={{ color: '#2e6f00' }}>•</span>
        <span>{renderInlineTokens(trimmed.slice(2))}</span>
      </div>
    );
  }
  if (!trimmed) return <div key={key} style={{ height: 6 }} />;
  return <div key={key} style={{ marginTop: key === 0 ? 0 : 4 }}>{renderInlineTokens(line)}</div>;
}

function FormattedCopilotText({ content }: { content: string }) {
  return <div style={{ lineHeight: 1.5 }}>{content.split('\n').map((line, i) => renderFormattedLine(line, i))}</div>;
}

const SAMPLE_PROMPTS = [
  'What should I restock today?',
  'Optimize purchases using a budget of ₹50,000',
  'Create an automation that checks shortages every morning',
  'Show me unusual inventory activity.',
  'Why is this product predicted to run out?',
  "How can I reduce next month's purchasing expenses?",
];

export function CopilotDrawer() {
  const { showCopilot, setShowCopilot, bumpDataVersion, setActiveTab, activeTab, activeWarehouseId } = useSupplyStore();
  const [messages, setMessages] = useState<ChatMsg[]>([
    {
      role: 'assistant',
      content:
        'Hi! I am your SupplyOS Copilot. Ask me to explain stockout risks, optimize purchases for any budget, review unusual movements, or draft a workflow automation.',
    },
  ]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (!showCopilot) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setShowCopilot(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [showCopilot, setShowCopilot]);

  if (!showCopilot) return null;

  const sendQuery = async (text: string) => {
    const q = text.trim();
    if (!q || sending) return;
    const historySlice = messages.slice(-8).map((m) => ({ role: m.role, content: m.content }));
    setMessages(prev => [...prev, { role: 'user', content: q }]);
    setInput('');
    setSending(true);
    try {
      const reply = await api.queryCopilot(q, activeWarehouseId, {
        pageContext: activeTab,
        history: historySlice,
      });
      setMessages(prev => [
        ...prev,
        {
          role: 'assistant',
          content: reply.answer,
          proposedAction: reply.proposed_action,
          cards: reply.cards,
          navigateTo: reply.navigate_to,
        },
      ]);
    } catch (err) {
      setMessages(prev => [
        ...prev,
        { role: 'assistant', content: `Unable to complete query: ${err instanceof Error ? err.message : 'error'}` },
      ]);
    } finally {
      setSending(false);
    }
  };

  const handleConfirmAction = async (idx: number, action: NonNullable<CopilotReply['proposed_action']>) => {
    try {
      if (action.type === 'save_workflow_draft' && action.workflow) {
        await api.createWorkflow(action.workflow);
        setMessages(prev =>
          prev.map((m, i) => (i === idx ? { ...m, actionDone: 'Workflow saved to SupplyFlow Automations!' } : m)),
        );
        bumpDataVersion();
        setActiveTab('automations');
      } else if (action.type === 'run_replenishment_workflow') {
        const wfs = await api.getWorkflows();
        const target = wfs.find(w => w.slug === 'intelligent-replenishment') ?? wfs[0];
        if (target) {
          await api.executeWorkflow(target.id, 'copilot_confirmed');
          setMessages(prev =>
            prev.map((m, i) => (i === idx ? { ...m, actionDone: 'Replenishment workflow executed — PO drafts staged for approval!' } : m)),
          );
          bumpDataVersion();
        }
      }
    } catch (err) {
      setMessages(prev => [
        ...prev,
        { role: 'assistant', content: `Action failed: ${err instanceof Error ? err.message : 'error'}` },
      ]);
    }
  };

  return (
    <div className="modal-backdrop" style={{ justifyItems: 'end', padding: 0 }}>
      <aside
        className="panel"
        style={{
          width: 460,
          maxWidth: '100%',
          height: '100dvh',
          borderRadius: 0,
          borderLeft: '2px solid #2e6f00',
          display: 'flex',
          flexDirection: 'column',
          gap: 12,
        }}
      >
        <div className="section-header" style={{ marginBottom: 0 }}>
          <div>
            <h2>SupplyOS AI Copilot</h2>
            <small>Controlled backend tools · Confirmation required for changes</small>
          </div>
          <button type="button" className="btn btn-sm" onClick={() => setShowCopilot(false)}>
            <X size={14} />
          </button>
        </div>

        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {SAMPLE_PROMPTS.map(p => (
            <button key={p} type="button" className="btn btn-sm" disabled={sending} onClick={() => void sendQuery(p)}>
              {p}
            </button>
          ))}
        </div>

        <div className="chat-log" style={{ flex: 1, minHeight: 0, maxHeight: 'none' }}>
          {messages.map((m, idx) => (
            <div key={idx} className={`chat-msg ${m.role}`}>
              <FormattedCopilotText content={m.content} />
              {m.cards && m.cards.length > 0 && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 8 }}>
                  {m.cards.map((card, cIdx) => (
                    <button
                      key={cIdx}
                      type="button"
                      className="rack-item-card"
                      style={{ textAlign: 'left', cursor: 'pointer', padding: '8px 10px' }}
                      onClick={() => {
                        setActiveTab(card.navigate_tab as NavTab);
                        setShowCopilot(false);
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                        <strong style={{ fontSize: 12 }}>{card.title}</strong>
                        <span className={`badge badge-${card.badge_color || 'yellow'}`}>{card.badge}</span>
                      </div>
                      <div style={{ fontSize: 11, color: '#4b5e42', marginTop: 2 }}>{card.subtitle}</div>
                    </button>
                  ))}
                </div>
              )}
              {m.navigateTo && (
                <div style={{ marginTop: 8 }}>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => {
                      setActiveTab(m.navigateTo!);
                      setShowCopilot(false);
                    }}
                  >
                    Open {m.navigateTo} <ArrowRight size={12} />
                  </button>
                </div>
              )}
              {m.proposedAction && !m.actionDone && (
                <div style={{ marginTop: 8 }}>
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    onClick={() => void handleConfirmAction(idx, m.proposedAction!)}
                  >
                    <Check size={12} /> {m.proposedAction.label}
                  </button>
                </div>
              )}
              {m.actionDone && (
                <div className="notice-banner notice-ok" style={{ marginTop: 8, fontSize: 11 }}>
                  {m.actionDone}
                </div>
              )}
            </div>
          ))}
        </div>

        <form
          style={{ display: 'flex', gap: 8 }}
          onSubmit={e => {
            e.preventDefault();
            void sendQuery(input);
          }}
        >
          <input
            style={{ flex: 1, padding: '9px 11px' }}
            placeholder="Ask Copilot or give an instruction..."
            value={input}
            onChange={e => setInput(e.target.value)}
          />
          <button type="submit" className="btn btn-primary" disabled={sending || !input.trim()}>
            <Send size={14} />
          </button>
        </form>
      </aside>
    </div>
  );
}
