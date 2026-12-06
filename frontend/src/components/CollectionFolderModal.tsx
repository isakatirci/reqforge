/**
 * Modal editor for Collection-level and Folder-level Auth, Variables, Pre-request & Post-response Scripts.
 */
import { useEffect, useState } from 'react';
import { X, Save, Plus, Trash2 } from 'lucide-react';
import { useWorkbenchStore, defaultAuth } from '../store/useWorkbenchStore';
import { AuthPanel } from './AuthPanel';
import { CodeEditor } from '../editors/CodeEditor';
import type { AuthConfig, VariableItem } from '../types/contracts';
import { createEmptyVar } from '../utils/urlSync';

type ModalTab = 'auth' | 'vars' | 'pre' | 'test';

export function CollectionFolderModal() {
  const editingEntity = useWorkbenchStore((s) => s.editingEntity);
  const collections = useWorkbenchStore((s) => s.collections);
  const folders = useWorkbenchStore((s) => s.folders);
  const theme = useWorkbenchStore((s) => s.settings.theme);
  const updateCollection = useWorkbenchStore((s) => s.updateCollection);
  const updateFolder = useWorkbenchStore((s) => s.updateFolder);
  const setEditingEntity = useWorkbenchStore((s) => s.setEditingEntity);

  const [tab, setTab] = useState<ModalTab>('auth');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [auth, setAuth] = useState<AuthConfig>(defaultAuth('noauth'));
  const [variables, setVariables] = useState<VariableItem[]>([]);
  const [preScript, setPreScript] = useState('');
  const [testScript, setTestScript] = useState('');

  const entity =
    editingEntity?.kind === 'collection'
      ? collections.find((c) => c.id === editingEntity.id) || null
      : editingEntity?.kind === 'folder'
        ? folders.find((f) => f.id === editingEntity.id) || null
        : null;

  useEffect(() => {
    if (!entity) return;
    setName(entity.name);
    setDescription(entity.description);
    setAuth(structuredClone(entity.auth));
    setVariables(structuredClone(entity.variables));
    setPreScript(entity.pre_request_script);
    setTestScript(entity.test_script);
  }, [entity]);

  if (!editingEntity || !entity) return null;

  const handleSave = async () => {
    const patch = {
      name: name.trim() || entity.name,
      description,
      auth,
      variables: variables.filter((v) => v.key.trim() !== ''),
      pre_request_script: preScript,
      test_script: testScript,
    };
    if (editingEntity.kind === 'collection') {
      await updateCollection(entity.id, patch);
    } else {
      await updateFolder(entity.id, patch);
    }
    setEditingEntity(null);
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
      <div className="w-full max-w-3xl h-[600px] rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#141722] shadow-2xl flex flex-col overflow-hidden text-xs">
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2 flex-1">
            <span className="uppercase text-[10px] font-semibold px-1.5 py-0.5 rounded bg-orange-500/15 text-orange-500">
              {editingEntity.kind}
            </span>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="text-sm font-semibold bg-transparent border-b border-transparent focus:border-orange-500 focus:outline-none text-slate-900 dark:text-slate-100 flex-1"
            />
          </div>
          <button
            type="button"
            onClick={() => setEditingEntity(null)}
            className="p-1 rounded hover:bg-slate-200 dark:hover:bg-slate-800 text-slate-400"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="px-4 pt-2 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2">
          {(
            [
              { id: 'auth', label: 'Authorization' },
              { id: 'vars', label: `Variables (${variables.length})` },
              { id: 'pre', label: 'Pre-request Script' },
              { id: 'test', label: 'Post-response Script' },
            ] as { id: ModalTab; label: string }[]
          ).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`px-3 py-1.5 border-b-2 transition ${
                tab === t.id
                  ? 'border-orange-500 text-orange-500 font-medium'
                  : 'border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex-1 min-h-0 p-4 overflow-hidden flex flex-col">
          {tab === 'auth' && (
            <AuthPanel auth={auth} onChange={setAuth} allowInherit={editingEntity.kind === 'folder'} />
          )}

          {tab === 'vars' && (
            <div className="flex flex-col h-full gap-2">
              <div className="flex-1 overflow-auto border border-slate-200 dark:border-slate-800 rounded">
                <table className="w-full border-collapse">
                  <thead className="sticky top-0 bg-slate-100 dark:bg-[#171a24] text-slate-500 border-b border-slate-200 dark:border-slate-800">
                    <tr>
                      <th className="w-8 p-2"></th>
                      <th className="p-2 text-left">Key</th>
                      <th className="p-2 text-left">Initial Value</th>
                      <th className="p-2 text-left">Current Value</th>
                      <th className="w-8 p-2"></th>
                    </tr>
                  </thead>
                  <tbody>
                    {variables.map((v, idx) => (
                      <tr key={v.id} className="border-b border-slate-200/70 dark:border-slate-800/70">
                        <td className="p-1 text-center">
                          <input
                            type="checkbox"
                            checked={v.enabled}
                            onChange={(e) =>
                              setVariables((p) => p.map((r, i) => (i === idx ? { ...r, enabled: e.target.checked } : r)))
                            }
                            className="accent-orange-500"
                          />
                        </td>
                        <td className="p-1">
                          <input
                            value={v.key}
                            onChange={(e) =>
                              setVariables((p) => p.map((r, i) => (i === idx ? { ...r, key: e.target.value } : r)))
                            }
                            className="w-full bg-transparent font-mono px-1.5 py-1 focus:outline-none"
                          />
                        </td>
                        <td className="p-1">
                          <input
                            value={v.initial_value}
                            onChange={(e) =>
                              setVariables((p) =>
                                p.map((r, i) => (i === idx ? { ...r, initial_value: e.target.value } : r)),
                              )
                            }
                            className="w-full bg-transparent font-mono px-1.5 py-1 focus:outline-none"
                          />
                        </td>
                        <td className="p-1">
                          <input
                            value={v.current_value}
                            onChange={(e) =>
                              setVariables((p) =>
                                p.map((r, i) => (i === idx ? { ...r, current_value: e.target.value } : r)),
                              )
                            }
                            className="w-full bg-transparent font-mono px-1.5 py-1 focus:outline-none"
                          />
                        </td>
                        <td className="p-1 text-center">
                          <button
                            type="button"
                            onClick={() => setVariables((p) => p.filter((_, i) => i !== idx))}
                            className="p-1 text-slate-400 hover:text-rose-400"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div>
                <button
                  type="button"
                  onClick={() => setVariables((p) => [...p, createEmptyVar()])}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded hover:bg-slate-200 dark:hover:bg-slate-800"
                >
                  <Plus className="w-3.5 h-3.5" />
                  Add Variable
                </button>
              </div>
            </div>
          )}

          {tab === 'pre' && (
            <CodeEditor value={preScript} onChange={setPreScript} language="javascript" theme={theme} />
          )}

          {tab === 'test' && (
            <CodeEditor value={testScript} onChange={setTestScript} language="javascript" theme={theme} />
          )}
        </div>

        <div className="px-4 py-3 border-t border-slate-200 dark:border-slate-800 flex justify-end gap-2">
          <button
            type="button"
            onClick={() => setEditingEntity(null)}
            className="px-3 py-1.5 rounded border border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-300"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={() => void handleSave()}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-orange-500 hover:bg-orange-600 text-white font-medium"
          >
            <Save className="w-3.5 h-3.5" />
            Save Changes
          </button>
        </div>
      </div>
    </div>
  );
}
