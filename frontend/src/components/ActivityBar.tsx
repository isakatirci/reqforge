/**
 * Modular Activity Bar driven by the SidebarModule interface.
 */
import type { SidebarModule } from '../types/contracts';

interface ActivityBarProps {
  modules: SidebarModule[];
  activeId: string;
  onSelect: (id: string) => void;
}

export function ActivityBar({ modules, activeId, onSelect }: ActivityBarProps) {
  return (
    <aside className="w-12 shrink-0 flex flex-col items-center py-2 gap-1.5 border-r border-slate-200 dark:border-slate-800 bg-slate-100 dark:bg-[#10131c]">
      {modules.map((mod) => {
        const active = mod.id === activeId;
        return (
          <button
            key={mod.id}
            type="button"
            title={mod.label}
            onClick={() => onSelect(mod.id)}
            className={`w-9 h-9 rounded-lg flex items-center justify-center transition relative ${
              active
                ? 'bg-orange-500/15 text-orange-500'
                : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 hover:bg-slate-200/70 dark:hover:bg-slate-800/70'
            }`}
          >
            {active && <span className="absolute left-0 top-2 bottom-2 w-0.5 rounded-r bg-orange-500" />}
            {mod.icon}
          </button>
        );
      })}
    </aside>
  );
}
