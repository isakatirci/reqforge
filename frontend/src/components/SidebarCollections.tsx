/**
 * Searchable Collections & Nested Folders Tree with full CRUD, reorder, duplicate, settings & export.
 */
import { useState, useMemo } from 'react';
import {
  ChevronRight,
  ChevronDown,
  Folder,
  FolderPlus,
  FilePlus,
  Plus,
  Trash2,
  Copy,
  Settings2,
  Download,
  Search,
  Pencil,
  ArrowUp,
  ArrowDown,
} from 'lucide-react';
import { bridgeApi } from '../bridge/api';
import { useWorkbenchStore } from '../store/useWorkbenchStore';
import type { CollectionModel, FolderModel, RequestModel } from '../types/contracts';
import { methodColor } from '../utils/urlSync';

export function SidebarCollections() {
  const collections = useWorkbenchStore((s) => s.collections);
  const folders = useWorkbenchStore((s) => s.folders);
  const requests = useWorkbenchStore((s) => s.requests);
  const createCollection = useWorkbenchStore((s) => s.createCollection);
  const updateCollection = useWorkbenchStore((s) => s.updateCollection);
  const deleteCollection = useWorkbenchStore((s) => s.deleteCollection);
  const duplicateCollection = useWorkbenchStore((s) => s.duplicateCollection);
  const createFolder = useWorkbenchStore((s) => s.createFolder);
  const updateFolder = useWorkbenchStore((s) => s.updateFolder);
  const deleteFolder = useWorkbenchStore((s) => s.deleteFolder);
  const duplicateFolder = useWorkbenchStore((s) => s.duplicateFolder);
  const createRequestInTree = useWorkbenchStore((s) => s.createRequestInTree);
  const deleteRequest = useWorkbenchStore((s) => s.deleteRequest);
  const duplicateRequest = useWorkbenchStore((s) => s.duplicateRequest);
  const moveItem = useWorkbenchStore((s) => s.moveItem);
  const openSavedRequest = useWorkbenchStore((s) => s.openSavedRequest);
  const setEditingEntity = useWorkbenchStore((s) => s.setEditingEntity);
  const addToast = useWorkbenchStore((s) => s.addToast);

  const [search, setSearch] = useState('');
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [creatingCol, setCreatingCol] = useState(false);
  const [newColName, setNewColName] = useState('');
  const [renaming, setRenaming] = useState<{ kind: 'collection' | 'folder' | 'request'; id: string; value: string } | null>(null);

  const q = search.trim().toLowerCase();

  const toggle = (id: string) => setExpanded((prev) => ({ ...prev, [id]: !(prev[id] ?? true) }));
  const isOpen = (id: string) => (q ? true : (expanded[id] ?? true));

  const foldersByKey = useMemo(() => {
    const map = new Map<string, FolderModel[]>();
    for (const f of folders) {
      const key = `${f.collection_id}::${f.parent_folder_id || ''}`;
      const list = map.get(key) || [];
      list.push(f);
      map.set(key, list);
    }
    for (const list of map.values()) list.sort((a, b) => a.sort_order - b.sort_order);
    return map;
  }, [folders]);

  const reqsByKey = useMemo(() => {
    const map = new Map<string, RequestModel[]>();
    for (const r of requests) {
      if (!r.collection_id) continue;
      if (q && !r.name.toLowerCase().includes(q) && !r.url.toLowerCase().includes(q) && !r.method.toLowerCase().includes(q)) {
        continue;
      }
      const key = `${r.collection_id}::${r.folder_id || ''}`;
      const list = map.get(key) || [];
      list.push(r);
      map.set(key, list);
    }
    for (const list of map.values()) list.sort((a, b) => a.sort_order - b.sort_order);
    return map;
  }, [requests, q]);

  const submitRename = async () => {
    if (!renaming || !renaming.value.trim()) {
      setRenaming(null);
      return;
    }
    const { kind, id, value } = renaming;
    setRenaming(null);
    if (kind === 'collection') await updateCollection(id, { name: value.trim() });
    else if (kind === 'folder') await updateFolder(id, { name: value.trim() });
    else {
      try {
        await bridgeApi.updateRequest(id, { name: value.trim() });
        await useWorkbenchStore.getState().refreshState();
      } catch (err) {
        addToast('error', err instanceof Error ? err.message : String(err));
      }
    }
  };

  const handleExportCollection = async (col: CollectionModel) => {
    try {
      const res = await bridgeApi.exportCollection(col.id, true);
      if (!res.cancelled && res.saved_path) {
        addToast('success', `Exported "${col.name}" to ${res.saved_path}`);
      } else if (!res.cancelled) {
        await navigator.clipboard.writeText(res.content);
        addToast('success', `Copied "${col.name}" Postman v2.1 JSON to clipboard`);
      }
    } catch (err) {
      addToast('error', err instanceof Error ? err.message : String(err));
    }
  };

  const renderRequestRow = (req: RequestModel, siblings: RequestModel[], idx: number, depth: number) => (
    <div
      key={req.id}
      style={{ paddingLeft: `${depth * 14 + 10}px` }}
      onClick={() => openSavedRequest(req)}
      className="group flex items-center justify-between pr-1.5 py-1 text-xs rounded hover:bg-slate-200/70 dark:hover:bg-slate-800/70 cursor-pointer"
    >
      <div className="flex items-center gap-1.5 min-w-0 flex-1">
        <span className={`font-mono font-bold text-[10px] w-10 shrink-0 ${methodColor(req.method)}`}>
          {req.method.slice(0, 6)}
        </span>
        {renaming?.kind === 'request' && renaming.id === req.id ? (
          <input
            autoFocus
            value={renaming.value}
            onClick={(e) => e.stopPropagation()}
            onChange={(e) => setRenaming({ ...renaming, value: e.target.value })}
            onBlur={() => void submitRename()}
            onKeyDown={(e) => e.key === 'Enter' && void submitRename()}
            className="bg-white dark:bg-slate-900 border border-orange-500 rounded px-1 py-0.5 text-xs w-full"
          />
        ) : (
          <span className="truncate text-slate-800 dark:text-slate-200">{req.name}</span>
        )}
      </div>
      <div
        className="hidden group-hover:flex items-center gap-0.5 shrink-0"
        onClick={(e) => e.stopPropagation()}
      >
        {idx > 0 && (
          <button
            type="button"
            title="Move up"
            onClick={() => void moveItem('request', req.id, req.collection_id!, req.folder_id, siblings[idx - 1].sort_order - 1)}
            className="p-0.5 text-slate-400 hover:text-slate-200"
          >
            <ArrowUp className="w-3 h-3" />
          </button>
        )}
        {idx < siblings.length - 1 && (
          <button
            type="button"
            title="Move down"
            onClick={() => void moveItem('request', req.id, req.collection_id!, req.folder_id, siblings[idx + 1].sort_order + 1)}
            className="p-0.5 text-slate-400 hover:text-slate-200"
          >
            <ArrowDown className="w-3 h-3" />
          </button>
        )}
        <button
          type="button"
          title="Rename"
          onClick={() => setRenaming({ kind: 'request', id: req.id, value: req.name })}
          className="p-0.5 text-slate-400 hover:text-slate-200"
        >
          <Pencil className="w-3 h-3" />
        </button>
        <button
          type="button"
          title="Duplicate"
          onClick={() => void duplicateRequest(req.id)}
          className="p-0.5 text-slate-400 hover:text-slate-200"
        >
          <Copy className="w-3 h-3" />
        </button>
        <button
          type="button"
          title="Delete"
          onClick={() => void deleteRequest(req.id)}
          className="p-0.5 text-slate-400 hover:text-rose-400"
        >
          <Trash2 className="w-3 h-3" />
        </button>
      </div>
    </div>
  );

  const renderFolder = (folder: FolderModel, depth: number) => {
    const open = isOpen(folder.id);
    const subFolders = foldersByKey.get(`${folder.collection_id}::${folder.id}`) || [];
    const childReqs = reqsByKey.get(`${folder.collection_id}::${folder.id}`) || [];

    return (
      <div key={folder.id}>
        <div
          style={{ paddingLeft: `${depth * 14 + 6}px` }}
          onClick={() => toggle(folder.id)}
          className="group flex items-center justify-between pr-1.5 py-1 text-xs rounded hover:bg-slate-200/70 dark:hover:bg-slate-800/70 cursor-pointer"
        >
          <div className="flex items-center gap-1 min-w-0 flex-1">
            {open ? <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0" /> : <ChevronRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />}
            <Folder className="w-3.5 h-3.5 text-amber-400 shrink-0" />
            {renaming?.kind === 'folder' && renaming.id === folder.id ? (
              <input
                autoFocus
                value={renaming.value}
                onClick={(e) => e.stopPropagation()}
                onChange={(e) => setRenaming({ ...renaming, value: e.target.value })}
                onBlur={() => void submitRename()}
                onKeyDown={(e) => e.key === 'Enter' && void submitRename()}
                className="bg-white dark:bg-slate-900 border border-orange-500 rounded px-1 py-0.5 text-xs w-full"
              />
            ) : (
              <span className="truncate font-medium text-slate-700 dark:text-slate-200">{folder.name}</span>
            )}
          </div>
          <div className="hidden group-hover:flex items-center gap-0.5 shrink-0" onClick={(e) => e.stopPropagation()}>
            <button
              type="button"
              title="Add Request"
              onClick={() => void createRequestInTree(folder.collection_id, folder.id)}
              className="p-0.5 text-slate-400 hover:text-emerald-400"
            >
              <FilePlus className="w-3 h-3" />
            </button>
            <button
              type="button"
              title="Add Subfolder"
              onClick={() => void createFolder(folder.collection_id, folder.id, 'New Folder')}
              className="p-0.5 text-slate-400 hover:text-amber-400"
            >
              <FolderPlus className="w-3 h-3" />
            </button>
            <button
              type="button"
              title="Folder Auth / Vars / Scripts"
              onClick={() => setEditingEntity({ kind: 'folder', id: folder.id })}
              className="p-0.5 text-slate-400 hover:text-orange-400"
            >
              <Settings2 className="w-3 h-3" />
            </button>
            <button
              type="button"
              title="Rename"
              onClick={() => setRenaming({ kind: 'folder', id: folder.id, value: folder.name })}
              className="p-0.5 text-slate-400 hover:text-slate-200"
            >
              <Pencil className="w-3 h-3" />
            </button>
            <button
              type="button"
              title="Duplicate"
              onClick={() => void duplicateFolder(folder.id)}
              className="p-0.5 text-slate-400 hover:text-slate-200"
            >
              <Copy className="w-3 h-3" />
            </button>
            <button
              type="button"
              title="Delete"
              onClick={() => void deleteFolder(folder.id)}
              className="p-0.5 text-slate-400 hover:text-rose-400"
            >
              <Trash2 className="w-3 h-3" />
            </button>
          </div>
        </div>
        {open && (
          <div>
            {subFolders.map((sf) => renderFolder(sf, depth + 1))}
            {childReqs.map((r, idx) => renderRequestRow(r, childReqs, idx, depth + 1))}
          </div>
        )}
      </div>
    );
  };

  return (
    <div className="flex flex-col h-full bg-slate-50 dark:bg-[#12151f]">
      <div className="p-2 border-b border-slate-200 dark:border-slate-800 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Collections
          </span>
          <button
            type="button"
            onClick={() => setCreatingCol(true)}
            title="New Collection"
            className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-xs bg-orange-500/15 text-orange-500 hover:bg-orange-500/25 transition"
          >
            <Plus className="w-3.5 h-3.5" />
            New
          </button>
        </div>

        {creatingCol && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (newColName.trim()) void createCollection(newColName);
              setNewColName('');
              setCreatingCol(false);
            }}
            className="flex gap-1"
          >
            <input
              autoFocus
              type="text"
              value={newColName}
              onChange={(e) => setNewColName(e.target.value)}
              placeholder="Collection name..."
              onBlur={() => setCreatingCol(false)}
              className="flex-1 rounded border border-orange-500 bg-white dark:bg-[#1a1d27] px-2 py-1 text-xs focus:outline-none"
            />
          </form>
        )}

        <div className="relative">
          <Search className="w-3.5 h-3.5 absolute left-2 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter collections..."
            className="w-full pl-7 pr-2 py-1 rounded text-xs border border-slate-200 dark:border-slate-700/80 bg-white dark:bg-[#1a1d27] focus:outline-none focus:border-orange-500"
          />
        </div>
      </div>

      <div className="flex-1 overflow-auto p-1.5 space-y-1">
        {collections.length === 0 ? (
          <div className="text-center py-8 px-3 text-xs text-slate-400 space-y-2">
            <p>No collections yet.</p>
            <button
              type="button"
              onClick={() => void createCollection('My API Collection')}
              className="px-3 py-1.5 rounded bg-orange-500 hover:bg-orange-600 text-white font-medium"
            >
              Create Collection
            </button>
          </div>
        ) : (
          collections.map((col) => {
            const open = isOpen(col.id);
            const rootFolders = foldersByKey.get(`${col.id}::`) || [];
            const rootReqs = reqsByKey.get(`${col.id}::`) || [];
            return (
              <div key={col.id}>
                <div
                  onClick={() => toggle(col.id)}
                  className="group flex items-center justify-between px-1.5 py-1.5 text-xs rounded hover:bg-slate-200/70 dark:hover:bg-slate-800/70 cursor-pointer"
                >
                  <div className="flex items-center gap-1 min-w-0 flex-1">
                    {open ? (
                      <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    ) : (
                      <ChevronRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    )}
                    {renaming?.kind === 'collection' && renaming.id === col.id ? (
                      <input
                        autoFocus
                        value={renaming.value}
                        onClick={(e) => e.stopPropagation()}
                        onChange={(e) => setRenaming({ ...renaming, value: e.target.value })}
                        onBlur={() => void submitRename()}
                        onKeyDown={(e) => e.key === 'Enter' && void submitRename()}
                        className="bg-white dark:bg-slate-900 border border-orange-500 rounded px-1 py-0.5 text-xs w-full"
                      />
                    ) : (
                      <span className="truncate font-semibold text-slate-900 dark:text-slate-100">{col.name}</span>
                    )}
                  </div>
                  <div
                    className="hidden group-hover:flex items-center gap-0.5 shrink-0"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <button
                      type="button"
                      title="Add Request"
                      onClick={() => void createRequestInTree(col.id, null)}
                      className="p-0.5 text-slate-400 hover:text-emerald-400"
                    >
                      <FilePlus className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Add Folder"
                      onClick={() => void createFolder(col.id, null, 'New Folder')}
                      className="p-0.5 text-slate-400 hover:text-amber-400"
                    >
                      <FolderPlus className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Collection Auth / Vars / Scripts"
                      onClick={() => setEditingEntity({ kind: 'collection', id: col.id })}
                      className="p-0.5 text-slate-400 hover:text-orange-400"
                    >
                      <Settings2 className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Export Postman v2.1 JSON"
                      onClick={() => void handleExportCollection(col)}
                      className="p-0.5 text-slate-400 hover:text-sky-400"
                    >
                      <Download className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Rename"
                      onClick={() => setRenaming({ kind: 'collection', id: col.id, value: col.name })}
                      className="p-0.5 text-slate-400 hover:text-slate-200"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Duplicate"
                      onClick={() => void duplicateCollection(col.id)}
                      className="p-0.5 text-slate-400 hover:text-slate-200"
                    >
                      <Copy className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      title="Delete"
                      onClick={() => void deleteCollection(col.id)}
                      className="p-0.5 text-slate-400 hover:text-rose-400"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
                {open && (
                  <div>
                    {rootFolders.map((f) => renderFolder(f, 1))}
                    {rootReqs.map((r, idx) => renderRequestRow(r, rootReqs, idx, 1))}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}
