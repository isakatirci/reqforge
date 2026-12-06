/**
 * Environments & Globals Sidebar + Full Variable Table Editor.
 */
import { useState, useEffect } from 'react';
import { Plus, Globe, Check, Copy, Trash2, Download, Save, Eye, EyeOff } from 'lucide-react';
import { bridgeApi } from '../bridge/api';
import { useWorkbenchStore } from '../store/useWorkbenchStore';
import type { VariableItem } from '../types/contracts';
import { createEmptyVar } from '../utils/urlSync';

export function SidebarEnvironments() {
  const environments = useWorkbenchStore((s) => s.environments);
  const activeEnvId = useWorkbenchStore((s) => s.settings.active_environment_id);
  const editingEnvTarget = useWorkbenchStore((s) => s.editingEnvTarget);
  const createEnvironment = useWorkbenchStore((s) => s.createEnvironment);
  const duplicateEnvironment = useWorkbenchStore((s) => s.duplicateEnvironment);
  const deleteEnvironment = useWorkbenchStore((s) => s.deleteEnvironment);
  const setActiveEnvironment = useWorkbenchStore((s) => s.setActiveEnvironment);
  const setEditingEnvTarget = useWorkbenchStore((s) => s.setEditingEnvTarget);
  const addToast = useWorkbenchStore((s) => s.addToast);

  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');

  const handleExportEnv = async (id: string, envName: string) => {
    try {
      const res = await bridgeApi.exportEnvironment(id, true);
      if (!res.cancelled && res.saved_path) {
        addToast('success', `Exported "${envName}" to ${res.saved_path}`);
      } else if (!res.cancelled) {
        await navigator.clipboard.writeText(res.content);
        addToast('success', `Copied "${envName}" JSON to clipboard`);
      }
    } catch (err) {
      addToast('error', err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div className="flex flex-col h-full bg-slate-50 dark:bg-[#12151f]">
      <div className="p-2 border-b border-slate-200 dark:border-slate-800 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Environments
          </span>
          <button
            type="button"
            onClick={() => setCreating(true)}
            className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-xs bg-orange-500/15 text-orange-500 hover:bg-orange-500/25"
          >
            <Plus className="w-3.5 h-3.5" />
            New
          </button>
        </div>

        {creating && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (name.trim()) void createEnvironment(name);
              setName('');
              setCreating(false);
            }}
          >
            <input
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              onBlur={() => setCreating(false)}
              placeholder="Environment name..."
              className="w-full rounded border border-orange-500 bg-white dark:bg-[#1a1d27] px-2 py-1 text-xs focus:outline-none"
            />
          </form>
        )}
      </div>

      <div className="flex-1 overflow-auto p-1.5 space-y-1 text-xs">
        <button
          type="button"
          onClick={() => setEditingEnvTarget({ kind: 'globals' })}
          className={`w-full flex items-center gap-2 px-2 py-1.5 rounded text-left transition ${
            editingEnvTarget?.kind === 'globals'
              ? 'bg-orange-500/15 text-orange-500 font-medium'
              : 'hover:bg-slate-200/70 dark:hover:bg-slate-800/70 text-slate-800 dark:text-slate-200'
          }`}
        >
          <Globe className="w-3.5 h-3.5 text-emerald-400" />
          <span>Globals</span>
        </button>

        <div className="border-t border-slate-200 dark:border-slate-800 my-1.5" />

        {environments.map((env) => {
          const isEditing = editingEnvTarget?.kind === 'environment' && editingEnvTarget.id === env.id;
          const isActive = activeEnvId === env.id;
          return (
            <div
              key={env.id}
              onClick={() => setEditingEnvTarget({ kind: 'environment', id: env.id })}
              className={`group flex items-center justify-between px-2 py-1.5 rounded cursor-pointer transition ${
                isEditing
                  ? 'bg-orange-500/15 text-orange-500 font-medium'
                  : 'hover:bg-slate-200/70 dark:hover:bg-slate-800/70 text-slate-800 dark:text-slate-200'
              }`}
            >
              <span className="truncate">{env.name}</span>
              <div className="flex items-center gap-1 shrink-0" onClick={(e) => e.stopPropagation()}>
                <button
                  type="button"
                  title={isActive ? 'Active environment' : 'Set as active'}
                  onClick={() => void setActiveEnvironment(isActive ? null : env.id)}
                  className={`p-0.5 rounded ${
                    isActive ? 'text-emerald-400' : 'opacity-0 group-hover:opacity-100 text-slate-400 hover:text-emerald-400'
                  }`}
                >
                  <Check className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  title="Export JSON"
                  onClick={() => void handleExportEnv(env.id, env.name)}
                  className="hidden group-hover:block p-0.5 text-slate-400 hover:text-sky-400"
                >
                  <Download className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  title="Duplicate"
                  onClick={() => void duplicateEnvironment(env.id)}
                  className="hidden group-hover:block p-0.5 text-slate-400 hover:text-slate-200"
                >
                  <Copy className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  title="Delete"
                  onClick={() => void deleteEnvironment(env.id)}
                  className="hidden group-hover:block p-0.5 text-slate-400 hover:text-rose-400"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** Main pane editor for Environments and Globals (initial_value, current_value, secret masking). */
export function EnvironmentEditorPane() {
  const editingEnvTarget = useWorkbenchStore((s) => s.editingEnvTarget);
  const environments = useWorkbenchStore((s) => s.environments);
  const globals = useWorkbenchStore((s) => s.globals);
  const updateEnvironment = useWorkbenchStore((s) => s.updateEnvironment);
  const updateGlobals = useWorkbenchStore((s) => s.updateGlobals);
  const setEditingEnvTarget = useWorkbenchStore((s) => s.setEditingEnvTarget);

  const [envName, setEnvName] = useState('');
  const [rows, setRows] = useState<VariableItem[]>([]);
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});

  const targetEnv =
    editingEnvTarget?.kind === 'environment'
      ? environments.find((e) => e.id === editingEnvTarget.id) || null
      : null;

  useEffect(() => {
    if (editingEnvTarget?.kind === 'globals') {
      setEnvName('Global Variables');
      setRows(structuredClone(globals));
    } else if (targetEnv) {
      setEnvName(targetEnv.name);
      setRows(structuredClone(targetEnv.variables));
    }
  }, [editingEnvTarget, targetEnv, globals]);

  if (!editingEnvTarget) return null;

  const isGlobals = editingEnvTarget.kind === 'globals';

  const handleSave = async () => {
    const cleaned = rows.filter((r) => r.key.trim() !== '');
    if (isGlobals) {
      await updateGlobals(cleaned);
    } else if (targetEnv) {
      await updateEnvironment(targetEnv.id, { name: envName.trim() || targetEnv.name, variables: cleaned });
    }
  };

  return (
    <div className="flex flex-col h-full p-4 bg-white dark:bg-[#0f1117] text-xs gap-3">
      <div className="flex items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-800 pb-3">
        <div className="flex items-center gap-2 flex-1">
          {isGlobals ? (
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">Globals</h2>
          ) : (
            <input
              type="text"
              value={envName}
              onChange={(e) => setEnvName(e.target.value)}
              className="text-base font-semibold bg-transparent border-b border-transparent focus:border-orange-500 focus:outline-none text-slate-900 dark:text-slate-100"
            />
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void handleSave()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-orange-500 hover:bg-orange-600 text-white font-medium"
          >
            <Save className="w-3.5 h-3.5" />
            Save
          </button>
          <button
            type="button"
            onClick={() => setEditingEnvTarget(null)}
            className="px-2.5 py-1.5 rounded border border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-300"
          >
            Back to Request
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-auto border border-slate-200 dark:border-slate-800 rounded">
        <table className="w-full border-collapse">
          <thead className="sticky top-0 bg-slate-100 dark:bg-[#171a24] text-slate-500 border-b border-slate-200 dark:border-slate-800">
            <tr>
              <th className="w-8 p-2"></th>
              <th className="p-2 text-left w-[24%]">Variable</th>
              <th className="p-2 text-left w-24">Type</th>
              <th className="p-2 text-left">Initial Value</th>
              <th className="p-2 text-left">Current Value</th>
              <th className="w-16 p-2"></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((v, idx) => {
              const mask = v.type === 'secret' && !revealed[v.id];
              return (
                <tr key={v.id} className="border-b border-slate-200/70 dark:border-slate-800/70">
                  <td className="p-1.5 text-center">
                    <input
                      type="checkbox"
                      checked={v.enabled}
                      onChange={(e) =>
                        setRows((prev) => prev.map((r, i) => (i === idx ? { ...r, enabled: e.target.checked } : r)))
                      }
                      className="accent-orange-500"
                    />
                  </td>
                  <td className="p-1.5">
                    <input
                      type="text"
                      value={v.key}
                      placeholder="variable_name"
                      onChange={(e) =>
                        setRows((prev) => prev.map((r, i) => (i === idx ? { ...r, key: e.target.value } : r)))
                      }
                      className="w-full bg-transparent font-mono px-1.5 py-1 rounded focus:outline-none focus:bg-slate-100 dark:focus:bg-slate-800"
                    />
                  </td>
                  <td className="p-1.5">
                    <select
                      value={v.type}
                      onChange={(e) =>
                        setRows((prev) =>
                          prev.map((r, i) => (i === idx ? { ...r, type: e.target.value as 'default' | 'secret' } : r)),
                        )
                      }
                      className="bg-slate-100 dark:bg-slate-800 rounded px-1.5 py-1 text-[11px]"
                    >
                      <option value="default">default</option>
                      <option value="secret">secret</option>
                    </select>
                  </td>
                  <td className="p-1.5">
                    <input
                      type={mask ? 'password' : 'text'}
                      value={v.initial_value}
                      onChange={(e) =>
                        setRows((prev) =>
                          prev.map((r, i) => (i === idx ? { ...r, initial_value: e.target.value } : r)),
                        )
                      }
                      className="w-full bg-transparent font-mono px-1.5 py-1 rounded focus:outline-none focus:bg-slate-100 dark:focus:bg-slate-800"
                    />
                  </td>
                  <td className="p-1.5">
                    <input
                      type={mask ? 'password' : 'text'}
                      value={v.current_value}
                      onChange={(e) =>
                        setRows((prev) =>
                          prev.map((r, i) => (i === idx ? { ...r, current_value: e.target.value } : r)),
                        )
                      }
                      className="w-full bg-transparent font-mono px-1.5 py-1 rounded focus:outline-none focus:bg-slate-100 dark:focus:bg-slate-800"
                    />
                  </td>
                  <td className="p-1.5 text-center">
                    <div className="inline-flex items-center gap-1">
                      {v.type === 'secret' && (
                        <button
                          type="button"
                          onClick={() => setRevealed((p) => ({ ...p, [v.id]: !p[v.id] }))}
                          className="p-1 text-slate-400 hover:text-slate-200"
                        >
                          {mask ? <Eye className="w-3.5 h-3.5" /> : <EyeOff className="w-3.5 h-3.5" />}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => setRows((prev) => prev.filter((_, i) => i !== idx))}
                        className="p-1 text-slate-400 hover:text-rose-400"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div>
        <button
          type="button"
          onClick={() => setRows((prev) => [...prev, createEmptyVar()])}
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded hover:bg-slate-200/70 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
        >
          <Plus className="w-3.5 h-3.5" />
          Add Variable
        </button>
      </div>
    </div>
  );
}
