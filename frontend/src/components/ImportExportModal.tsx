/**
 * Modals for Import (Postman v2.0/v2.1, Environment, cURL, OpenAPI 3.x),
 * Save Request to Collection, and Export Request as cURL.
 */
import { useEffect, useState } from 'react';
import { X, Upload, FolderOpen, Copy, Check } from 'lucide-react';
import { bridgeApi } from '../bridge/api';
import { useWorkbenchStore } from '../store/useWorkbenchStore';

export function ImportModal() {
  const open = useWorkbenchStore((s) => s.importModalOpen);
  const setOpen = useWorkbenchStore((s) => s.setImportModalOpen);
  const refreshState = useWorkbenchStore((s) => s.refreshState);
  const openNewTab = useWorkbenchStore((s) => s.openNewTab);
  const addToast = useWorkbenchStore((s) => s.addToast);

  const [format, setFormat] = useState<'auto' | 'postman_collection' | 'postman_environment' | 'curl' | 'openapi'>('auto');
  const [content, setContent] = useState('');
  const [busy, setBusy] = useState(false);

  if (!open) return null;

  const handleLoadFile = async () => {
    try {
      const res = await bridgeApi.readFileViaDialog('Select Postman / OpenAPI / cURL File');
      if (!res.cancelled && res.content) {
        setContent(res.content);
      }
    } catch (err) {
      addToast('error', err instanceof Error ? err.message : String(err));
    }
  };

  const handleImport = async () => {
    if (!content.trim()) {
      addToast('error', 'Paste content or choose a file to import');
      return;
    }
    setBusy(true);
    try {
      const result = await bridgeApi.importData({ format, content });
      await refreshState();
      if (result.kind === 'collection' && result.collection) {
        addToast('success', `Imported collection "${result.collection.name}" (${result.requests?.length || 0} requests)`);
      } else if (result.kind === 'environment' && result.environment) {
        addToast('success', `Imported environment "${result.environment.name}"`);
      } else if (result.kind === 'request' && result.request) {
        openNewTab(result.request, true);
        addToast('success', `Imported cURL request "${result.request.name}"`);
      }
      setContent('');
      setOpen(false);
    } catch (err) {
      addToast('error', err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
      <div className="w-full max-w-2xl rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#141722] shadow-2xl overflow-hidden text-xs">
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div className="font-semibold text-sm text-slate-900 dark:text-slate-100 flex items-center gap-2">
            <Upload className="w-4 h-4 text-orange-500" />
            Import Collection, Environment, cURL or OpenAPI 3.x
          </div>
          <button type="button" onClick={() => setOpen(false)} className="p-1 text-slate-400 hover:text-slate-200">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <label className="text-slate-500">Format:</label>
              <select
                value={format}
                onChange={(e) => setFormat(e.target.value as typeof format)}
                className="rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#1a1d27] px-2 py-1 text-xs"
              >
                <option value="auto">Auto-detect</option>
                <option value="postman_collection">Postman Collection v2.0 / v2.1</option>
                <option value="postman_environment">Postman Environment JSON</option>
                <option value="curl">cURL Command</option>
                <option value="openapi">OpenAPI 3.0 / 3.1 (JSON / YAML)</option>
              </select>
            </div>
            <button
              type="button"
              onClick={() => void handleLoadFile()}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <FolderOpen className="w-3.5 h-3.5" />
              Choose Local File
            </button>
          </div>

          <textarea
            rows={12}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            placeholder="Paste raw Postman v2.1 JSON, Postman Environment JSON, cURL command, or OpenAPI 3.0/3.1 JSON/YAML..."
            className="w-full rounded border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-[#0f1117] p-2.5 font-mono text-[11px] focus:outline-none focus:border-orange-500 resize-none"
          />
        </div>

        <div className="px-4 py-3 border-t border-slate-200 dark:border-slate-800 flex justify-end gap-2">
          <button
            type="button"
            onClick={() => setOpen(false)}
            className="px-3 py-1.5 rounded border border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-300"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleImport()}
            className="px-4 py-1.5 rounded bg-orange-500 hover:bg-orange-600 text-white font-medium disabled:opacity-50"
          >
            {busy ? 'Importing...' : 'Import'}
          </button>
        </div>
      </div>
    </div>
  );
}

export function SaveRequestModal() {
  const tabId = useWorkbenchStore((s) => s.saveModalTabId);
  const setSaveModalTabId = useWorkbenchStore((s) => s.setSaveModalTabId);
  const tabs = useWorkbenchStore((s) => s.tabs);
  const collections = useWorkbenchStore((s) => s.collections);
  const folders = useWorkbenchStore((s) => s.folders);
  const createCollection = useWorkbenchStore((s) => s.createCollection);
  const saveTabToCollection = useWorkbenchStore((s) => s.saveTabToCollection);

  const tab = tabs.find((t) => t.tabId === tabId) || null;
  const [name, setName] = useState('');
  const [collectionId, setCollectionId] = useState('');
  const [folderId, setFolderId] = useState('');
  const [newColName, setNewColName] = useState('');

  useEffect(() => {
    if (!tab) return;
    setName(tab.request.name || 'Untitled Request');
    setCollectionId(tab.request.collection_id || collections[0]?.id || '');
    setFolderId(tab.request.folder_id || '');
  }, [tab, collections]);

  if (!tabId || !tab) return null;

  const colFolders = folders.filter((f) => f.collection_id === collectionId);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    let targetCol = collectionId;
    if (!targetCol) {
      const created = await createCollection(newColName.trim() || 'Default Collection');
      if (!created) return;
      targetCol = created.id;
    }
    await saveTabToCollection(tabId, name, targetCol, folderId || null);
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="w-full max-w-md rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#141722] shadow-2xl overflow-hidden text-xs"
      >
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <span className="font-semibold text-sm">Save Request</span>
          <button type="button" onClick={() => setSaveModalTabId(null)} className="text-slate-400">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 space-y-3">
          <div>
            <label className="block text-[11px] text-slate-500 mb-1">Request Name</label>
            <input
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#1a1d27] px-2.5 py-1.5"
            />
          </div>

          {collections.length > 0 ? (
            <>
              <div>
                <label className="block text-[11px] text-slate-500 mb-1">Collection</label>
                <select
                  value={collectionId}
                  onChange={(e) => {
                    setCollectionId(e.target.value);
                    setFolderId('');
                  }}
                  className="w-full rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#1a1d27] px-2.5 py-1.5"
                >
                  {collections.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              {colFolders.length > 0 && (
                <div>
                  <label className="block text-[11px] text-slate-500 mb-1">Folder (optional)</label>
                  <select
                    value={folderId}
                    onChange={(e) => setFolderId(e.target.value)}
                    className="w-full rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#1a1d27] px-2.5 py-1.5"
                  >
                    <option value="">Collection Root</option>
                    {colFolders.map((f) => (
                      <option key={f.id} value={f.id}>
                        {f.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </>
          ) : (
            <div>
              <label className="block text-[11px] text-slate-500 mb-1">New Collection Name</label>
              <input
                value={newColName}
                onChange={(e) => setNewColName(e.target.value)}
                placeholder="My Collection"
                className="w-full rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#1a1d27] px-2.5 py-1.5"
              />
            </div>
          )}
        </div>

        <div className="px-4 py-3 border-t border-slate-200 dark:border-slate-800 flex justify-end gap-2">
          <button
            type="button"
            onClick={() => setSaveModalTabId(null)}
            className="px-3 py-1.5 rounded border border-slate-300 dark:border-slate-700"
          >
            Cancel
          </button>
          <button type="submit" className="px-4 py-1.5 rounded bg-orange-500 hover:bg-orange-600 text-white font-medium">
            Save
          </button>
        </div>
      </form>
    </div>
  );
}

export function CurlExportModal() {
  const tabId = useWorkbenchStore((s) => s.curlModalTabId);
  const setCurlModalTabId = useWorkbenchStore((s) => s.setCurlModalTabId);
  const tabs = useWorkbenchStore((s) => s.tabs);
  const activeEnvId = useWorkbenchStore((s) => s.settings.active_environment_id);
  const addToast = useWorkbenchStore((s) => s.addToast);

  const tab = tabs.find((t) => t.tabId === tabId) || null;
  const [resolveVars, setResolveVars] = useState(false);
  const [curlText, setCurlText] = useState('');
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!tab) return;
    let active = true;
    void bridgeApi
      .exportRequestCurl(tab.request, resolveVars, tab.request.collection_id, tab.request.folder_id, activeEnvId)
      .then((res) => {
        if (active) setCurlText(res.curl);
      })
      .catch((err) => {
        if (active) addToast('error', err instanceof Error ? err.message : String(err));
      });
    return () => {
      active = false;
    };
  }, [tab, resolveVars, activeEnvId, addToast]);

  if (!tabId || !tab) return null;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(curlText);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      addToast('error', 'Clipboard unavailable');
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
      <div className="w-full max-w-2xl rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#141722] shadow-2xl overflow-hidden text-xs">
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <span className="font-semibold text-sm">Export as cURL</span>
          <button type="button" onClick={() => setCurlModalTabId(null)} className="text-slate-400">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 space-y-3">
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={resolveVars}
              onChange={(e) => setResolveVars(e.target.checked)}
              className="accent-orange-500"
            />
            <span>Resolve {'{{variables}}'} using active environment/collection/globals</span>
          </label>
          <pre className="p-3 rounded border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0f1117] font-mono text-[11px] overflow-auto max-h-72 select-text whitespace-pre-wrap break-all">
            {curlText}
          </pre>
        </div>

        <div className="px-4 py-3 border-t border-slate-200 dark:border-slate-800 flex justify-end gap-2">
          <button
            type="button"
            onClick={() => void handleCopy()}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-orange-500 hover:bg-orange-600 text-white font-medium"
          >
            {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
            {copied ? 'Copied!' : 'Copy cURL'}
          </button>
        </div>
      </div>
    </div>
  );
}
