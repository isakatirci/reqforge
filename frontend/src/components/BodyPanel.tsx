/**
 * Request Body panel supporting none, form-data, x-www-form-urlencoded, raw (with beautify & validation), and binary.
 */
import { useMemo } from 'react';
import { FolderOpen, Sparkles, CheckCircle2, AlertCircle } from 'lucide-react';
import { bridgeApi } from '../bridge/api';
import { CodeEditor } from '../editors/CodeEditor';
import { KeyValueTable } from './KeyValueTable';
import type { BodyMode, RawLanguage, RequestBody } from '../types/contracts';

interface BodyPanelProps {
  body: RequestBody;
  theme: 'dark' | 'light';
  onChange: (next: RequestBody) => void;
}

const MODES: { id: BodyMode; label: string }[] = [
  { id: 'none', label: 'none' },
  { id: 'formdata', label: 'form-data' },
  { id: 'urlencoded', label: 'x-www-form-urlencoded' },
  { id: 'raw', label: 'raw' },
  { id: 'binary', label: 'binary' },
];

export function BodyPanel({ body, theme, onChange }: BodyPanelProps) {
  const patch = (p: Partial<RequestBody>) => onChange({ ...body, ...p });

  const jsonValidation = useMemo(() => {
    if (body.mode !== 'raw' || body.raw_language !== 'json' || !body.raw.trim()) return null;
    try {
      JSON.parse(body.raw);
      return { valid: true, message: 'Valid JSON' };
    } catch (err) {
      return { valid: false, message: err instanceof Error ? err.message : 'Invalid JSON' };
    }
  }, [body.mode, body.raw, body.raw_language]);

  const beautifyRaw = () => {
    if (body.raw_language === 'json') {
      try {
        patch({ raw: JSON.stringify(JSON.parse(body.raw), null, 2) });
      } catch {
        // Invalid JSON left as-is; validation badge reports exact error
      }
    }
  };

  const pickBinary = async () => {
    try {
      const res = await bridgeApi.pickFile('Select Binary Request Body File');
      if (res.path) patch({ binary_path: res.path });
    } catch {
      // ignore
    }
  };

  return (
    <div className="flex flex-col h-full gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-3">
          {MODES.map((m) => (
            <label key={m.id} className="inline-flex items-center gap-1.5 cursor-pointer text-slate-700 dark:text-slate-300">
              <input
                type="radio"
                name="body-mode"
                checked={body.mode === m.id}
                onChange={() => patch({ mode: m.id })}
                className="accent-orange-500"
              />
              <span>{m.label}</span>
            </label>
          ))}
        </div>

        {body.mode === 'raw' && (
          <div className="flex items-center gap-2">
            {jsonValidation && (
              <span
                title={jsonValidation.message}
                className={`inline-flex items-center gap-1 text-[11px] ${
                  jsonValidation.valid ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {jsonValidation.valid ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertCircle className="w-3.5 h-3.5" />}
                {jsonValidation.valid ? 'Valid JSON' : 'Invalid JSON'}
              </span>
            )}
            <select
              value={body.raw_language}
              onChange={(e) => patch({ raw_language: e.target.value as RawLanguage })}
              className="rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#1a1d27] px-2 py-0.5 text-xs text-slate-800 dark:text-slate-200 focus:outline-none"
            >
              <option value="json">JSON</option>
              <option value="xml">XML</option>
              <option value="html">HTML</option>
              <option value="javascript">JavaScript</option>
              <option value="text">Text</option>
            </select>
            {body.raw_language === 'json' && (
              <button
                type="button"
                onClick={beautifyRaw}
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-800 hover:bg-slate-300 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-200"
              >
                <Sparkles className="w-3 h-3" />
                Beautify
              </button>
            )}
          </div>
        )}
      </div>

      <div className="flex-1 min-h-0">
        {body.mode === 'none' && (
          <div className="h-full flex items-center justify-center text-xs text-slate-400">
            This request does not have a body.
          </div>
        )}

        {body.mode === 'formdata' && (
          <KeyValueTable
            rows={body.formdata}
            onChange={(rows) => patch({ formdata: rows })}
            allowFileType
            keyPlaceholder="Field"
            valuePlaceholder="Value / File"
          />
        )}

        {body.mode === 'urlencoded' && (
          <KeyValueTable
            rows={body.urlencoded}
            onChange={(rows) => patch({ urlencoded: rows })}
            keyPlaceholder="Key"
            valuePlaceholder="Value"
          />
        )}

        {body.mode === 'raw' && (
          <CodeEditor
            value={body.raw}
            onChange={(val) => patch({ raw: val })}
            language={body.raw_language}
            theme={theme}
          />
        )}

        {body.mode === 'binary' && (
          <div className="p-4 border border-dashed border-slate-300 dark:border-slate-700 rounded-lg flex flex-col gap-3 max-w-lg">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void pickBinary()}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-orange-500 hover:bg-orange-600 text-white text-xs font-medium"
              >
                <FolderOpen className="w-3.5 h-3.5" />
                Choose File
              </button>
              {body.binary_path && (
                <button
                  type="button"
                  onClick={() => patch({ binary_path: '' })}
                  className="text-xs text-slate-400 hover:text-rose-400"
                >
                  Clear
                </button>
              )}
            </div>
            <input
              type="text"
              value={body.binary_path}
              onChange={(e) => patch({ binary_path: e.target.value })}
              placeholder="Absolute local file path..."
              className="w-full rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#1a1d27] px-2.5 py-1.5 text-xs font-mono"
            />
          </div>
        )}
      </div>
    </div>
  );
}
