/**
 * Ctrl+K Quick Search & Command Palette across requests, collections, environments, and actions.
 */
import { useMemo, useState } from 'react';
import { Search, Plus, Upload, Globe, Layers } from 'lucide-react';
import { useWorkbenchStore } from '../store/useWorkbenchStore';
import { methodColor } from '../utils/urlSync';

export function CommandPalette() {
  const open = useWorkbenchStore((s) => s.commandPaletteOpen);
  const setOpen = useWorkbenchStore((s) => s.setCommandPaletteOpen);
  const requests = useWorkbenchStore((s) => s.requests);
  const collections = useWorkbenchStore((s) => s.collections);
  const environments = useWorkbenchStore((s) => s.environments);
  const openSavedRequest = useWorkbenchStore((s) => s.openSavedRequest);
  const openNewTab = useWorkbenchStore((s) => s.openNewTab);
  const setImportModalOpen = useWorkbenchStore((s) => s.setImportModalOpen);
  const setActiveEnvironment = useWorkbenchStore((s) => s.setActiveEnvironment);
  const setEditingEntity = useWorkbenchStore((s) => s.setEditingEntity);

  const [query, setQuery] = useState('');

  const items = useMemo(() => {
    const q = query.trim().toLowerCase();
    const out: { id: string; group: string; label: string; badge?: string; badgeClass?: string; run: () => void }[] = [
      {
        id: 'act-new-tab',
        group: 'Actions',
        label: 'New Request Tab (Ctrl+T)',
        run: () => openNewTab(),
      },
      {
        id: 'act-import',
        group: 'Actions',
        label: 'Import Postman / cURL / OpenAPI...',
        run: () => setImportModalOpen(true),
      },
      ...requests.map((r) => ({
        id: `req-${r.id}`,
        group: 'Requests',
        label: `${r.name} — ${r.url}`,
        badge: r.method,
        badgeClass: methodColor(r.method),
        run: () => openSavedRequest(r),
      })),
      ...collections.map((c) => ({
        id: `col-${c.id}`,
        group: 'Collections',
        label: `Edit Collection: ${c.name}`,
        run: () => setEditingEntity({ kind: 'collection', id: c.id }),
      })),
      ...environments.map((e) => ({
        id: `env-${e.id}`,
        group: 'Environments',
        label: `Activate Environment: ${e.name}`,
        run: () => void setActiveEnvironment(e.id),
      })),
    ];
    if (!q) return out.slice(0, 20);
    return out.filter((i) => i.label.toLowerCase().includes(q) || (i.badge && i.badge.toLowerCase().includes(q))).slice(0, 25);
  }, [query, requests, collections, environments, openNewTab, setImportModalOpen, openSavedRequest, setEditingEntity, setActiveEnvironment]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 bg-black/60 flex items-start justify-center pt-20 p-4"
      onClick={() => setOpen(false)}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#141722] shadow-2xl overflow-hidden text-xs"
      >
        <div className="flex items-center gap-2 px-3 py-2.5 border-b border-slate-200 dark:border-slate-800">
          <Search className="w-4 h-4 text-slate-400" />
          <input
            autoFocus
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setOpen(false);
              if (e.key === 'Enter' && items[0]) {
                items[0].run();
                setQuery('');
                setOpen(false);
              }
            }}
            placeholder="Jump to request, collection, environment, or command..."
            className="flex-1 bg-transparent text-sm focus:outline-none text-slate-900 dark:text-slate-100"
          />
          <kbd className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-slate-400">
            ESC
          </kbd>
        </div>

        <div className="max-h-80 overflow-auto p-1.5 space-y-0.5">
          {items.length === 0 ? (
            <div className="py-6 text-center text-slate-400">No matches found</div>
          ) : (
            items.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  item.run();
                  setQuery('');
                  setOpen(false);
                }}
                className="w-full flex items-center justify-between gap-2 px-2.5 py-2 rounded hover:bg-orange-500/15 text-left transition"
              >
                <div className="flex items-center gap-2 min-w-0">
                  {item.badge ? (
                    <span className={`font-mono font-bold text-[10px] w-11 shrink-0 ${item.badgeClass}`}>
                      {item.badge}
                    </span>
                  ) : item.group === 'Environments' ? (
                    <Globe className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                  ) : item.group === 'Collections' ? (
                    <Layers className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                  ) : item.id === 'act-import' ? (
                    <Upload className="w-3.5 h-3.5 text-sky-400 shrink-0" />
                  ) : (
                    <Plus className="w-3.5 h-3.5 text-orange-400 shrink-0" />
                  )}
                  <span className="truncate text-slate-800 dark:text-slate-200">{item.label}</span>
                </div>
                <span className="text-[10px] text-slate-400 shrink-0">{item.group}</span>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
