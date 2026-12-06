/**
 * Bidirectional URL <-> Query Parameters synchronization & formatting helpers.
 */
import type { KeyValueRow, VariableItem } from '../types/contracts';

export function makeId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return 'id-' + Math.random().toString(36).slice(2) + Date.now().toString(36);
}

export function createEmptyKV(type: 'text' | 'file' = 'text'): KeyValueRow {
  return { id: makeId(), key: '', value: '', description: '', enabled: true, type };
}

export function createEmptyVar(): VariableItem {
  return { id: makeId(), key: '', initial_value: '', current_value: '', type: 'default', enabled: true };
}

/**
 * Parse query string from a raw URL (preserving {{variables}} untouched without URL-encoding them)
 * and merge with existing disabled params so toggling a param off doesn't lose it.
 */
export function syncParamsFromUrl(url: string, existingParams: KeyValueRow[]): KeyValueRow[] {
  const qIdx = url.indexOf('?');
  const disabledExisting = existingParams.filter((p) => !p.enabled && (p.key || p.value));
  const enabledExisting = existingParams.filter((p) => p.enabled);
  const hashIdx = qIdx >= 0 ? url.indexOf('#', qIdx) : -1;
  const queryStr = qIdx >= 0 ? url.slice(qIdx + 1, hashIdx >= 0 ? hashIdx : undefined) : '';

  if (!queryStr) {
    return disabledExisting;
  }

  const parsed: KeyValueRow[] = [];
  const pairs = queryStr.split('&');
  for (let i = 0; i < pairs.length; i++) {
    const seg = pairs[i];
    if (seg === '' && pairs.length === 1) continue;
    const eqIdx = seg.indexOf('=');
    const key = eqIdx >= 0 ? seg.slice(0, eqIdx) : seg;
    const value = eqIdx >= 0 ? seg.slice(eqIdx + 1) : '';
    const match = enabledExisting[i];
    parsed.push({
      id: match?.id || makeId(),
      key,
      value,
      description: match?.description || '',
      enabled: true,
      type: 'text',
    });
  }
  return [...parsed, ...disabledExisting];
}

/**
 * Rebuild URL query string from enabled rows in the Params table while preserving {{variables}}.
 */
export function syncUrlFromParams(url: string, params: KeyValueRow[]): string {
  const hashIdx = url.indexOf('#');
  const fragment = hashIdx >= 0 ? url.slice(hashIdx) : '';
  const withoutHash = hashIdx >= 0 ? url.slice(0, hashIdx) : url;
  const qIdx = withoutHash.indexOf('?');
  const base = qIdx >= 0 ? withoutHash.slice(0, qIdx) : withoutHash;

  const enabled = params.filter((p) => p.enabled && (p.key !== '' || p.value !== ''));
  if (enabled.length === 0) {
    return base + fragment;
  }
  const qs = enabled.map((p) => (p.value !== '' ? `${p.key}=${p.value}` : p.key)).join('&');
  return `${base}?${qs}${fragment}`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatDuration(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

export const METHOD_COLORS: Record<string, string> = {
  GET: 'text-emerald-400',
  POST: 'text-amber-400',
  PUT: 'text-sky-400',
  PATCH: 'text-violet-400',
  DELETE: 'text-rose-400',
  HEAD: 'text-teal-400',
  OPTIONS: 'text-indigo-400',
};

export function methodColor(method: string): string {
  return METHOD_COLORS[method.toUpperCase()] || 'text-slate-300';
}

export function statusBadgeClass(code: number | null): string {
  if (code === null) return 'bg-rose-500/15 text-rose-400 border-rose-500/30';
  if (code >= 200 && code < 300) return 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30';
  if (code >= 300 && code < 400) return 'bg-sky-500/15 text-sky-400 border-sky-500/30';
  if (code >= 400 && code < 500) return 'bg-amber-500/15 text-amber-400 border-amber-500/30';
  return 'bg-rose-500/15 text-rose-400 border-rose-500/30';
}
