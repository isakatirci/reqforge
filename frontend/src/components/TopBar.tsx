/**
 * Top bar: Brand, Command Palette trigger, Import button, Environment selector,
 * Eye quick-look popover, split layout toggle, and Dark/Light theme toggle.
 */
import { useState, useRef, useEffect } from 'react';
import {
  Eye,
  Upload,
  Search,
  Sun,
  Moon,
  Columns2,
  Rows2,
  Zap,
} from 'lucide-react';
import { useWorkbenchStore } from '../store/useWorkbenchStore';

export function TopBar() {
  const environments = useWorkbenchStore((s) => s.environments);
  const globals = useWorkbenchStore((s) => s.globals);
  const settings = useWorkbenchStore((s) => s.settings);
  const setActiveEnvironment = useWorkbenchStore((s) => s.setActiveEnvironment);
  const updateSettings = useWorkbenchStore((s) => s.updateSettings);
  const setImportModalOpen = useWorkbenchStore((s) => s.setImportModalOpen);
  const setCommandPaletteOpen = useWorkbenchStore((s) => s.setCommandPaletteOpen);

  const [quickLookOpen, setQuickLookOpen] = useState(false);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!quickLookOpen) return;
    const handler = (e: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setQuickLookOpen(false);
      }
    };
    window.addEventListener('mousedown', handler);
    return () => window.removeEventListener('mousedown', handler);
  }, [quickLookOpen]);

  const activeEnv = environments.find((e) => e.id === settings.active_environment_id) || null;

  return (
    <header className="h-11 shrink-0 flex items-center justify-between px-3 border-b border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#131620]">
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-1.5 font-semibold text-sm tracking-tight text-slate-900 dark:text-slate-100">
          <span className="inline-flex items-center justify-center w-6 h-6 rounded-md bg-orange-500 text-white">
            <Zap className="w-3.5 h-3.5" />
          </span>
          <span>ReqForge</span>
          <span className="text-[10px] font-normal px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-slate-500 dark:text-slate-400">
            Local
          </span>
        </div>

        <button
          type="button"
          onClick={() => setImportModalOpen(true)}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-medium bg-slate-200/80 hover:bg-slate-300/80 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 transition"
        >
          <Upload className="w-3.5 h-3.5" />
          Import
        </button>

        <button
          type="button"
          onClick={() => setCommandPaletteOpen(true)}
          className="hidden sm:inline-flex items-center gap-2 px-2.5 py-1 rounded text-xs border border-slate-200 dark:border-slate-700/80 bg-white dark:bg-[#1a1d27] text-slate-500 dark:text-slate-400 hover:border-slate-400 dark:hover:border-slate-600 transition w-56 justify-between"
        >
          <span className="inline-flex items-center gap-1.5">
            <Search className="w-3.5 h-3.5" />
            Search requests...
          </span>
          <kbd className="text-[10px] font-mono px-1 rounded bg-slate-100 dark:bg-slate-800">Ctrl+K</kbd>
        </button>
      </div>

      <div className="flex items-center gap-2">
        {/* Environment Selector */}
        <select
          aria-label="Active Environment"
          value={settings.active_environment_id || ''}
          onChange={(e) => void setActiveEnvironment(e.target.value || null)}
          className="h-7 rounded text-xs px-2 border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#1a1d27] text-slate-800 dark:text-slate-200 focus:outline-none focus:border-orange-500 max-w-[180px]"
        >
          <option value="">No Environment</option>
          {environments.map((env) => (
            <option key={env.id} value={env.id}>
              {env.name}
            </option>
          ))}
        </select>

        {/* Eye Quick-Look Popover */}
        <div className="relative" ref={popoverRef}>
          <button
            type="button"
            title="Environment & Globals Quick Look"
            onClick={() => setQuickLookOpen((v) => !v)}
            className={`p-1.5 rounded border transition ${
              quickLookOpen
                ? 'border-orange-500 text-orange-500 bg-orange-500/10'
                : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-slate-800'
            }`}
          >
            <Eye className="w-3.5 h-3.5" />
          </button>

          {quickLookOpen && (
            <div className="absolute right-0 top-full mt-1.5 w-[380px] max-h-[420px] overflow-auto rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#181b25] shadow-2xl p-3 z-50 text-xs">
              <div className="mb-3">
                <div className="font-semibold text-slate-900 dark:text-slate-100 mb-1.5 flex items-center justify-between">
                  <span>Environment: {activeEnv ? activeEnv.name : 'None'}</span>
                  <span className="text-[10px] text-slate-400">{activeEnv?.variables.length || 0} vars</span>
                </div>
                {activeEnv && activeEnv.variables.length > 0 ? (
                  <div className="space-y-1">
                    {activeEnv.variables.map((v) => (
                      <div
                        key={v.id}
                        className={`flex items-center justify-between gap-2 px-2 py-1 rounded bg-slate-50 dark:bg-slate-900/60 font-mono text-[11px] ${
                          !v.enabled ? 'opacity-45 line-through' : ''
                        }`}
                      >
                        <span className="text-orange-500 dark:text-orange-400 truncate">{v.key}</span>
                        <span className="text-slate-600 dark:text-slate-300 truncate max-w-[190px]">
                          {v.type === 'secret' ? '••••••••' : v.current_value || v.initial_value}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-slate-400 italic">No active environment variables</p>
                )}
              </div>

              <div className="border-t border-slate-200 dark:border-slate-800 pt-2.5">
                <div className="font-semibold text-slate-900 dark:text-slate-100 mb-1.5 flex items-center justify-between">
                  <span>Globals</span>
                  <span className="text-[10px] text-slate-400">{globals.length} vars</span>
                </div>
                {globals.length > 0 ? (
                  <div className="space-y-1">
                    {globals.map((v) => (
                      <div
                        key={v.id}
                        className={`flex items-center justify-between gap-2 px-2 py-1 rounded bg-slate-50 dark:bg-slate-900/60 font-mono text-[11px] ${
                          !v.enabled ? 'opacity-45 line-through' : ''
                        }`}
                      >
                        <span className="text-emerald-600 dark:text-emerald-400 truncate">{v.key}</span>
                        <span className="text-slate-600 dark:text-slate-300 truncate max-w-[190px]">
                          {v.type === 'secret' ? '••••••••' : v.current_value || v.initial_value}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-slate-400 italic">No global variables</p>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Split Layout Toggle */}
        <button
          type="button"
          title={`Switch to ${settings.layout === 'horizontal' ? 'vertical' : 'horizontal'} split`}
          onClick={() =>
            void updateSettings({ layout: settings.layout === 'horizontal' ? 'vertical' : 'horizontal' })
          }
          className="p-1.5 rounded border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-slate-800 transition"
        >
          {settings.layout === 'horizontal' ? <Rows2 className="w-3.5 h-3.5" /> : <Columns2 className="w-3.5 h-3.5" />}
        </button>

        {/* Theme Toggle */}
        <button
          type="button"
          title={`Switch to ${settings.theme === 'dark' ? 'light' : 'dark'} theme`}
          onClick={() => void updateSettings({ theme: settings.theme === 'dark' ? 'light' : 'dark' })}
          className="p-1.5 rounded border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-slate-800 transition"
        >
          {settings.theme === 'dark' ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
        </button>
      </div>
    </header>
  );
}
