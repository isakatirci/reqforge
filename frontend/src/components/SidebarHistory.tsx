/**
 * Chronological Request History sidebar grouped by date, searchable, with reopen, save, and clear.
 */
import { useMemo, useState } from 'react';
import { Search, Trash2, BookmarkPlus } from 'lucide-react';
import { useWorkbenchStore } from '../store/useWorkbenchStore';
import type { HistoryItem } from '../types/contracts';
import { formatDuration, methodColor } from '../utils/urlSync';

function dateGroupLabel(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return 'Earlier';
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  if (d.toDateString() === today.toDateString()) return 'Today';
  if (d.toDateString() === yesterday.toDateString()) return 'Yesterday';
  return d.toISOString().slice(0, 10);
}

export function SidebarHistory() {
  const history = useWorkbenchStore((s) => s.history);
  const openFromHistory = useWorkbenchStore((s) => s.openFromHistory);
  const deleteHistoryItem = useWorkbenchStore((s) => s.deleteHistoryItem);
  const clearHistory = useWorkbenchStore((s) => s.clearHistory);
  const setSaveModalTabId = useWorkbenchStore((s) => s.setSaveModalTabId);
  const [search, setSearch] = useState('');

  const grouped = useMemo(() => {
    const q = search.trim().toLowerCase();
    const filtered = q
      ? history.filter(
          (h) =>
            h.url.toLowerCase().includes(q) ||
            h.resolved_url.toLowerCase().includes(q) ||
            h.method.toLowerCase().includes(q),
        )
      : history;

    const map = new Map<string, HistoryItem[]>();
    for (const item of filtered) {
      const lbl = dateGroupLabel(item.executed_at);
      const list = map.get(lbl) || [];
      list.push(item);
      map.set(lbl, list);
    }
    return Array.from(map.entries());
  }, [history, search]);

  const handleSaveHistory = (item: HistoryItem) => {
    openFromHistory(item);
    const activeId = useWorkbenchStore.getState().activeTabId;
    if (activeId) setSaveModalTabId(activeId);
  };

  return (
    <div className="flex flex-col h-full bg-slate-50 dark:bg-[#12151f]">
      <div className="p-2 border-b border-slate-200 dark:border-slate-800 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            History
          </span>
          {history.length > 0 && (
            <button
              type="button"
              onClick={() => void clearHistory()}
              className="text-[11px] text-slate-400 hover:text-rose-400 transition"
            >
              Clear All
            </button>
          )}
        </div>
        <div className="relative">
          <Search className="w-3.5 h-3.5 absolute left-2 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter history..."
            className="w-full pl-7 pr-2 py-1 rounded text-xs border border-slate-200 dark:border-slate-700/80 bg-white dark:bg-[#1a1d27] focus:outline-none focus:border-orange-500"
          />
        </div>
      </div>

      <div className="flex-1 overflow-auto p-1.5 space-y-3 text-xs">
        {grouped.length === 0 ? (
          <div className="text-center py-8 text-slate-400">No request history yet.</div>
        ) : (
          grouped.map(([label, items]) => (
            <div key={label} className="space-y-1">
              <div className="px-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">{label}</div>
              {items.map((item) => (
                <div
                  key={item.id}
                  onClick={() => openFromHistory(item)}
                  className="group flex items-start justify-between gap-1.5 px-2 py-1.5 rounded hover:bg-slate-200/70 dark:hover:bg-slate-800/70 cursor-pointer"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className={`font-mono font-bold text-[10px] shrink-0 ${methodColor(item.method)}`}>
                        {item.method.slice(0, 6)}
                      </span>
                      <span className="truncate font-mono text-[11px] text-slate-800 dark:text-slate-200">
                        {item.resolved_url || item.url}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 mt-0.5 text-[10px] font-mono text-slate-400">
                      <span>{item.status_code ?? 'ERR'}</span>
                      <span>{formatDuration(item.elapsed_ms)}</span>
                    </div>
                  </div>
                  <div
                    className="hidden group-hover:flex items-center gap-0.5 shrink-0"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <button
                      type="button"
                      title="Save to Collection"
                      onClick={() => handleSaveHistory(item)}
                      className="p-1 text-slate-400 hover:text-emerald-400"
                    >
                      <BookmarkPlus className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Delete"
                      onClick={() => void deleteHistoryItem(item.id)}
                      className="p-1 text-slate-400 hover:text-rose-400"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
