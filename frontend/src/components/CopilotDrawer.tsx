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
      return <strong key={i} style={{ color: '#edf3f7' }}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={i} style={{ background: '#0e171d', padding: '1px 5px', borderRadius: 4, fontSize: '0.9em' }}>{part.slice(1, -1)}</code>;
    }
    return <span key={i}>{part}</span>;
  });
}

function renderFormattedLine(line: string, key: number) {
  const trimmed = line.trim();
  if (trimmed.startsWith('- ') || trimmed.startsWith('• ')) {
    return (
      <div key={key} style={{ display: 'flex', gap: 6, paddingLeft: 6, marginTop: 3 }}>
        <span style={{ color: '#ffb43c' }}>•</span>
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

