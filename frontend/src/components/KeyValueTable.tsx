/**
 * Reusable Key-Value-Description table supporting enable/disable toggles and form-data file picker.
 */
import { Plus, Trash2, FolderOpen } from 'lucide-react';
import { bridgeApi } from '../bridge/api';
import type { KeyValueRow } from '../types/contracts';
import { createEmptyKV } from '../utils/urlSync';

interface KeyValueTableProps {
  rows: KeyValueRow[];
  onChange: (rows: KeyValueRow[]) => void;
  allowFileType?: boolean;
  keyPlaceholder?: string;
  valuePlaceholder?: string;
}

export function KeyValueTable({
  rows,
  onChange,
  allowFileType = false,
  keyPlaceholder = 'Key',
  valuePlaceholder = 'Value',
}: KeyValueTableProps) {
  const updateRow = (idx: number, patch: Partial<KeyValueRow>) => {
    const next = rows.map((r, i) => (i === idx ? { ...r, ...patch } : r));
    onChange(next);
  };

  const addRow = () => onChange([...rows, createEmptyKV()]);

  const removeRow = (idx: number) => onChange(rows.filter((_, i) => i !== idx));

  const pickFileForRow = async (idx: number) => {
    try {
      const res = await bridgeApi.pickFile('Select File for Form Field');
      if (res.path) {
        updateRow(idx, { value: res.path, type: 'file' });
      }
    } catch {
      // Ignore if dialog unavailable
    }
  };

  return (
    <div className="flex flex-col h-full">
      <div className="overflow-auto flex-1 border border-slate-200 dark:border-slate-800 rounded">
        <table className="w-full text-xs border-collapse">
          <thead className="sticky top-0 bg-slate-100 dark:bg-[#171a24] text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800">
            <tr>
              <th className="w-8 p-1.5 text-center"></th>
              <th className="p-1.5 text-left font-medium w-[28%]">{keyPlaceholder}</th>
              {allowFileType && <th className="p-1.5 text-left font-medium w-20">Type</th>}
              <th className="p-1.5 text-left font-medium">{valuePlaceholder}</th>
              <th className="p-1.5 text-left font-medium w-[26%]">Description</th>
              <th className="w-8 p-1.5"></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, idx) => (
              <tr
                key={row.id}
                className="border-b border-slate-200/70 dark:border-slate-800/70 hover:bg-slate-50 dark:hover:bg-slate-800/30"
              >
                <td className="p-1 text-center">
                  <input
                    type="checkbox"
                    checked={row.enabled}
                    onChange={(e) => updateRow(idx, { enabled: e.target.checked })}
                    className="accent-orange-500 cursor-pointer"
                  />
                </td>
                <td className="p-1">
                  <input
                    type="text"
                    value={row.key}
                    placeholder={keyPlaceholder}
                    onChange={(e) => updateRow(idx, { key: e.target.value })}
                    className="w-full bg-transparent px-1.5 py-1 font-mono text-slate-900 dark:text-slate-100 focus:outline-none focus:bg-slate-100 dark:focus:bg-slate-800/70 rounded"
                  />
                </td>
                {allowFileType && (
                  <td className="p-1">
                    <select
                      value={row.type}
                      onChange={(e) => updateRow(idx, { type: e.target.value as 'text' | 'file', value: '' })}
                      className="w-full bg-slate-100 dark:bg-slate-800 text-slate-800 dark:text-slate-200 rounded px-1 py-1 text-[11px] focus:outline-none"
                    >
                      <option value="text">Text</option>
                      <option value="file">File</option>
                    </select>
                  </td>
                )}
                <td className="p-1">
                  {allowFileType && row.type === 'file' ? (
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => void pickFileForRow(idx)}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded bg-slate-200 dark:bg-slate-800 hover:bg-slate-300 dark:hover:bg-slate-700 text-[11px] shrink-0"
                      >
                        <FolderOpen className="w-3 h-3" />
                        Select File
                      </button>
                      <input
                        type="text"
                        value={row.value}
                        placeholder="File path..."
                        onChange={(e) => updateRow(idx, { value: e.target.value })}
                        className="w-full bg-transparent px-1 py-1 font-mono text-[11px] text-slate-700 dark:text-slate-300 focus:outline-none"
                      />
                    </div>
                  ) : (
                    <input
                      type="text"
                      value={row.value}
                      placeholder={valuePlaceholder}
                      onChange={(e) => updateRow(idx, { value: e.target.value })}
                      className="w-full bg-transparent px-1.5 py-1 font-mono text-slate-900 dark:text-slate-100 focus:outline-none focus:bg-slate-100 dark:focus:bg-slate-800/70 rounded"
                    />
                  )}
                </td>
                <td className="p-1">
                  <input
                    type="text"
                    value={row.description}
                    placeholder="Description"
                    onChange={(e) => updateRow(idx, { description: e.target.value })}
                    className="w-full bg-transparent px-1.5 py-1 text-slate-600 dark:text-slate-400 focus:outline-none focus:bg-slate-100 dark:focus:bg-slate-800/70 rounded"
                  />
                </td>
                <td className="p-1 text-center">
                  <button
                    type="button"
                    title="Remove row"
                    onClick={() => removeRow(idx)}
                    className="p-1 text-slate-400 hover:text-rose-400 transition"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="pt-1.5">
        <button
          type="button"
          onClick={addRow}
          className="inline-flex items-center gap-1 px-2 py-1 text-xs rounded text-slate-600 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-slate-800 transition"
        >
          <Plus className="w-3.5 h-3.5" />
          Add Row
        </button>
      </div>
    </div>
  );
}
