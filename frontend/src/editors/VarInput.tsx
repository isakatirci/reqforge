/**
 * Input with live {{variable}} highlighting and hover resolved-value tooltip.
 */
import { useMemo, useState } from 'react';
import { useWorkbenchStore } from '../store/useWorkbenchStore';

const VAR_TOKEN_RE = /(\{\{\s*[^{}\s]+\s*\}\})/g;
const DYNAMIC_DESC: Record<string, string> = {
  $guid: 'Dynamic UUID v4',
  $randomUUID: 'Dynamic UUID v4',
  $timestamp: 'Unix epoch seconds',
  $isoTimestamp: 'UTC ISO-8601 timestamp',
  $randomInt: 'Random integer (0..1000)',
  $randomEmail: 'Random email address',
};

interface VarInputProps {
  value: string;
  onChange: (val: string) => void;
  placeholder?: string;
  collectionId?: string | null;
  folderId?: string | null;
  className?: string;
  onKeyDown?: (e: React.KeyboardEvent<HTMLInputElement>) => void;
}

export function VarInput({
  value,
  onChange,
  placeholder = '',
  collectionId = null,
  folderId = null,
  className = '',
  onKeyDown,
}: VarInputProps) {
  const [hoveredVar, setHoveredVar] = useState<string | null>(null);
  const collections = useWorkbenchStore((s) => s.collections);
  const folders = useWorkbenchStore((s) => s.folders);
  const environments = useWorkbenchStore((s) => s.environments);
  const globals = useWorkbenchStore((s) => s.globals);
  const activeEnvId = useWorkbenchStore((s) => s.settings.active_environment_id);

  // Build resolved variable lookup respecting Environment > Folder > Collection > Global > Dynamic
  const varMap = useMemo(() => {
    const map = new Map<string, { value: string; scope: string; isSecret: boolean }>();
    const addList = (items: { key: string; initial_value: string; current_value: string; type: string; enabled: boolean }[], scope: string) => {
      for (const v of items) {
        if (v.enabled && v.key) {
          const eff = v.current_value !== '' ? v.current_value : v.initial_value;
          map.set(v.key, { value: eff, scope, isSecret: v.type === 'secret' });
        }
      }
    };
    addList(globals, 'Global');
    const col = collectionId ? collections.find((c) => c.id === collectionId) : undefined;
    if (col) addList(col.variables, 'Collection');
    if (folderId) {
      const chain: typeof folders = [];
      let cur = folders.find((f) => f.id === folderId);
      while (cur) {
        chain.unshift(cur);
        cur = cur.parent_folder_id ? folders.find((f) => f.id === cur!.parent_folder_id) : undefined;
      }
      for (const f of chain) addList(f.variables, `Folder: ${f.name}`);
    }
    const env = activeEnvId ? environments.find((e) => e.id === activeEnvId) : undefined;
    if (env) addList(env.variables, `Env: ${env.name}`);
    return map;
  }, [globals, collections, folders, environments, activeEnvId, collectionId, folderId]);

  const tokens = useMemo(() => {
    if (!value || !value.includes('{{')) return [];
    const seen = new Set<string>();
    const found: string[] = [];
    for (const part of value.split(VAR_TOKEN_RE)) {
      if (part.startsWith('{{') && part.endsWith('}}')) {
        const name = part.slice(2, -2).trim();
        if (name && !seen.has(name)) {
          seen.add(name);
          found.push(name);
        }
      }
    }
    return found;
  }, [value]);

  const getVarInfo = (name: string) => {
    const entry = varMap.get(name);
    if (entry) return entry;
    if (DYNAMIC_DESC[name]) return { value: DYNAMIC_DESC[name], scope: 'Dynamic', isSecret: false };
    return null;
  };

  return (
    <div className={`relative flex-1 min-w-0 ${className}`}>
      <input
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={onKeyDown}
        placeholder={placeholder}
        spellCheck={false}
        className="w-full h-full bg-transparent text-sm font-mono px-2.5 text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none"
      />
      {tokens.length > 0 && (
        <div className="flex flex-wrap items-center gap-1 px-2 pb-1 pt-0.5 border-t border-slate-200/70 dark:border-slate-800/70 bg-slate-50/60 dark:bg-slate-900/40">
          {tokens.map((name) => {
            const info = getVarInfo(name);
            const resolved = Boolean(info);
            return (
              <div
                key={name}
                className="relative"
                onMouseEnter={() => setHoveredVar(name)}
                onMouseLeave={() => setHoveredVar((h) => (h === name ? null : h))}
              >
                <span
                  className={`inline-flex items-center px-1.5 py-0.5 rounded text-[11px] font-mono cursor-default border ${
                    resolved
                      ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border-emerald-500/30'
                      : 'bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-500/30'
                  }`}
                >
                  {`{{${name}}}`}
                </span>
                {hoveredVar === name && (
                  <div className="absolute left-0 top-full mt-1 z-50 min-w-[210px] max-w-[340px] rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181b25] shadow-xl p-2 text-xs">
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="font-mono font-semibold text-slate-900 dark:text-slate-100">{name}</span>
                      <span
                        className={`text-[10px] px-1.5 py-0.5 rounded ${
                          info ? 'bg-indigo-500/20 text-indigo-600 dark:text-indigo-300' : 'bg-rose-500/20 text-rose-400'
                        }`}
                      >
                        {info ? info.scope : 'Unresolved'}
                      </span>
                    </div>
                    <div className="font-mono text-[11px] break-all text-slate-600 dark:text-slate-300">
                      {info ? (info.isSecret ? '•••••••• (secret)' : info.value || '(empty)') : 'Variable not defined in active scopes'}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
