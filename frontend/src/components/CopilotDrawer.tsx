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

