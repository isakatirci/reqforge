/**
 * Multi-tab request strip with method badges, dirty dots, close controls, and New Tab button.
 */
import { Plus, X } from 'lucide-react';
import { useWorkbenchStore } from '../store/useWorkbenchStore';
import { methodColor } from '../utils/urlSync';

export function TabBar() {
  const tabs = useWorkbenchStore((s) => s.tabs);
  const activeTabId = useWorkbenchStore((s) => s.activeTabId);
  const editingEnvTarget = useWorkbenchStore((s) => s.editingEnvTarget);
  const setActiveTab = useWorkbenchStore((s) => s.setActiveTab);
  const closeTab = useWorkbenchStore((s) => s.closeTab);
  const openNewTab = useWorkbenchStore((s) => s.openNewTab);

  return (
    <div className="h-9 shrink-0 flex items-center border-b border-slate-200 dark:border-slate-800 bg-slate-100/80 dark:bg-[#11141d] overflow-x-auto">
      {tabs.map((tab) => {
        const isActive = tab.tabId === activeTabId && !editingEnvTarget;
        return (
          <div
            key={tab.tabId}
            onClick={() => setActiveTab(tab.tabId)}
            className={`group flex items-center gap-2 h-full px-3 border-r border-slate-200 dark:border-slate-800 cursor-pointer shrink-0 max-w-[210px] text-xs transition ${
              isActive
                ? 'bg-white dark:bg-[#0f1117] text-slate-900 dark:text-slate-100 border-t-2 border-t-orange-500'
                : 'text-slate-500 dark:text-slate-400 hover:bg-slate-200/60 dark:hover:bg-slate-800/50'
            }`}
          >
            <span className={`font-mono font-bold text-[10px] shrink-0 ${methodColor(tab.request.method)}`}>
              {tab.request.method.slice(0, 6)}
            </span>
            <span className="truncate">{tab.request.name || 'Untitled'}</span>
            {tab.dirty && <span className="w-1.5 h-1.5 rounded-full bg-orange-400 shrink-0" title="Unsaved changes" />}
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                closeTab(tab.tabId);
              }}
              className="p-0.5 rounded opacity-60 group-hover:opacity-100 hover:bg-slate-200 dark:hover:bg-slate-700 shrink-0"
              title="Close tab (Ctrl+W)"
            >
              <X className="w-3 h-3" />
            </button>
          </div>
        );
      })}
      <button
        type="button"
        onClick={() => openNewTab()}
        title="New Tab (Ctrl+T)"
        className="h-full px-2.5 text-slate-500 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-slate-200/70 dark:hover:bg-slate-800/70 transition shrink-0"
      >
        <Plus className="w-4 h-4" />
      </button>
    </div>
  );
}
