/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import { useCallback, useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import { fieldMessage } from './fieldMessage.js';
import type { ShowToast } from '../../core/toast.jsx';
import type { AiConfig, AiKeys, AiSaved, StatusLine } from './types.js';

/** What the form lacks before it can be sent, or null. */
function geminiProblem({ geminiModel, geminiCfg, geminiKey, metaKey, geminiDailyCap }: {
  geminiModel: string;
  geminiCfg: AiConfig | null;
  geminiKey: string;
  metaKey: string;
  geminiDailyCap: string;
}) {
  const isMuse = geminiModel.startsWith('muse-');
  if (isMuse && !geminiCfg?.meta_configured && !metaKey.trim()) {
    return fieldMessage(`Please enter a Meta AI API key for ${geminiModel}.`, 'meta_api_key');
  }
  if (!isMuse && !geminiCfg?.gemini_configured && !geminiCfg?.configured && !geminiKey.trim()) {
    return fieldMessage('Please enter a Gemini API key.', 'api_key');
  }
  const parsedCap = Number.parseFloat(geminiDailyCap);
  if (!Number.isFinite(parsedCap) || parsedCap < 0) {
    return fieldMessage('Enter a daily spend cap, or 0 for unlimited.', 'daily_spend_limit_usd');
  }
  return null;
}

const savedConfig = (prev: AiConfig | null, res: AiSaved): AiConfig => ({
  ...(prev || {}),
  configured: !!res.configured,
  gemini_configured: res.gemini_configured ?? prev?.gemini_configured,
  meta_configured: res.meta_configured ?? prev?.meta_configured,
  model: res.model,
  source: res.source,
  daily_spend_limit_usd: res.daily_spend_limit_usd,
  external_search_urls: res.external_search_urls || [],
});

const clearedConfig = (prev: AiConfig | null, res: AiKeys): AiConfig => ({
  ...(prev || {}),
  configured: !!res.configured,
  gemini_configured: !!res.gemini_configured,
  meta_configured: !!res.meta_configured,
  model: res.model,
  source: res.source,
});

export function useGeminiSettings(showToast: ShowToast) {
  const [geminiCfg, setGeminiCfg] = useState<AiConfig | null>(null);
  const [geminiKey, setGeminiKey] = useState('');
  const [metaKey, setMetaKey] = useState('');
  const [geminiModel, setGeminiModel] = useState('gemini-3.5-flash-lite');
  const [geminiDailyCap, setGeminiDailyCap] = useState('1.00');
  const [externalUrls, setExternalUrls] = useState<string[]>([]);
  const [geminiBusy, setGeminiBusy] = useState(false);
  const [geminiMsg, setGeminiMsg] = useState<StatusLine>({ text: '', isError: false });
  const [geminiError, setGeminiError] = useState<unknown>(null);

  const applyGemini = useCallback((ai: AiConfig) => {
    setGeminiCfg(ai);
    setGeminiModel(ai.model || 'gemini-3.5-flash-lite');
    if (ai.daily_spend_limit_usd !== undefined && ai.daily_spend_limit_usd !== null) {
      setGeminiDailyCap(String(ai.daily_spend_limit_usd));
    }
    setExternalUrls(Array.isArray(ai.external_search_urls) ? ai.external_search_urls : []);
  }, []);

  // Boolean(geminiCfg) is checked first, so the casts hold.
  useUnsavedChanges(Boolean(geminiCfg) && (
    Boolean(geminiKey.trim() || metaKey.trim())
    || geminiModel !== ((geminiCfg as AiConfig).model || 'gemini-3.5-flash-lite')
    || Number.parseFloat(geminiDailyCap) !== Number((geminiCfg as AiConfig).daily_spend_limit_usd ?? 1)
    || JSON.stringify(externalUrls.map((u) => u.trim()).filter(Boolean)) !== JSON.stringify((geminiCfg as AiConfig).external_search_urls || [])
  ), { within: '/app/integrations' });

  async function saveGemini(e: React.FormEvent) {
    e.preventDefault();
    setGeminiMsg({ text: '', isError: false });
    setGeminiError(null);
    const problem = geminiProblem({ geminiModel, geminiCfg, geminiKey, metaKey, geminiDailyCap });
    if (problem) {
      setGeminiError(problem);
      return;
    }
    const parsedCap = Number.parseFloat(geminiDailyCap);
    setGeminiBusy(true);
    try {
      const payload: Record<string, string | number | string[]> = {
        model: geminiModel,
        daily_spend_limit_usd: parsedCap,
        external_search_urls: externalUrls.map((u) => u.trim()).filter(Boolean),
      };
      if (geminiKey.trim()) payload.api_key = geminiKey.trim();
      if (metaKey.trim()) payload.meta_api_key = metaKey.trim();
      const res = await api<AiSaved>('/api/ai/config', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      setGeminiCfg((prev) => savedConfig(prev, res));
      setExternalUrls(Array.isArray(res.external_search_urls) ? res.external_search_urls : []);
      setGeminiKey('');
      setMetaKey('');
      setGeminiMsg({ text: `Verified and saved (${res.model}).`, isError: false });
      showToast(`Saved AI settings (${res.model})`, 'ok');
      window.dispatchEvent(new CustomEvent('dockethall:ai-config-changed'));
    } catch (err) {
      setGeminiError(err);
    } finally {
      setGeminiBusy(false);
    }
  }

  async function removeGeminiKeys() {
    if (!(await confirmAction({ title: 'Remove the stored AI API keys?', message: 'The model, spend cap and external websites are kept. To use AI again, enter the keys again.', confirmLabel: 'Remove', danger: true }))) return;
    setGeminiBusy(true);
    setGeminiMsg({ text: '', isError: false });
    setGeminiError(null);
    try {
      const res = await api<AiSaved>('/api/ai/config', { method: 'DELETE' });
      setGeminiCfg((prev) => clearedConfig(prev, res));
      setGeminiKey('');
      setMetaKey('');
      setGeminiMsg({ text: 'AI API keys removed.', isError: false });
      showToast('AI API keys removed', 'ok');
      window.dispatchEvent(new CustomEvent('dockethall:ai-config-changed'));
    } catch (err) {
      setGeminiError(err);
    } finally {
      setGeminiBusy(false);
    }
  }

  return {
    geminiCfg, geminiKey, setGeminiKey, metaKey, setMetaKey, geminiModel, setGeminiModel, geminiDailyCap, setGeminiDailyCap,
    externalUrls, setExternalUrls, geminiBusy, geminiMsg, geminiError, applyGemini, saveGemini, removeGeminiKeys,
  };
}

export type GeminiSettings = ReturnType<typeof useGeminiSettings>;
