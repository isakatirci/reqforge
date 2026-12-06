/**
 * Response Viewer pane: Status/Timing breakdown/Size bar, Body (Pretty/Raw/Preview),
 * searchable Headers, Cookies table, Test Results, Console logs, Copy & Save-to-File.
 */
import { useMemo, useState } from 'react';
import {
  Copy,
  Download,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Clock,
  Loader2,
  Search,
} from 'lucide-react';
import { bridgeApi } from '../bridge/api';
import { useWorkbenchStore } from '../store/useWorkbenchStore';
import { CodeEditor, type EditorLanguage } from '../editors/CodeEditor';
import { formatBytes, formatDuration, statusBadgeClass } from '../utils/urlSync';

type RespTab = 'body' | 'headers' | 'cookies' | 'tests' | 'console';
type BodyViewMode = 'pretty' | 'raw' | 'preview';

function detectLanguage(contentType: string, text: string): EditorLanguage {
  const ct = contentType.toLowerCase();
  if (ct.includes('json')) return 'json';
  if (ct.includes('html')) return 'html';
  if (ct.includes('xml') || ct.includes('svg')) return 'xml';
  if (ct.includes('javascript')) return 'javascript';
  const trimmed = text.trimStart();
  if (trimmed.startsWith('{') || trimmed.startsWith('[')) {
    try {
      JSON.parse(text);
      return 'json';
    } catch {
      // fall through
    }
  }
  if (trimmed.startsWith('<!DOCTYPE html') || trimmed.startsWith('<html')) return 'html';
  if (trimmed.startsWith('<?xml')) return 'xml';
  return 'text';
}

export function ResponseViewer() {
  const tabs = useWorkbenchStore((s) => s.tabs);
  const activeTabId = useWorkbenchStore((s) => s.activeTabId);
  const theme = useWorkbenchStore((s) => s.settings.theme);
  const addToast = useWorkbenchStore((s) => s.addToast);

  const [respTab, setRespTab] = useState<RespTab>('body');
  const [bodyMode, setBodyMode] = useState<BodyViewMode>('pretty');
  const [headerSearch, setHeaderSearch] = useState('');
  const [showTimingTooltip, setShowTimingTooltip] = useState(false);

  const tab = tabs.find((t) => t.tabId === activeTabId);
  const resp = tab?.response || null;

  const detectedLang = useMemo(
    () => (resp ? detectLanguage(resp.content_type, resp.body_text) : 'text'),
    [resp],
  );

  const prettyBody = useMemo(() => {
    if (!resp) return '';
    if (detectedLang === 'json' && !resp.truncated) {
      try {
        return JSON.stringify(JSON.parse(resp.body_text), null, 2);
      } catch {
        return resp.body_text;
      }
    }
    return resp.body_text;
  }, [resp, detectedLang]);

  const filteredHeaders = useMemo(() => {
    if (!resp) return [];
    const q = headerSearch.trim().toLowerCase();
    if (!q) return resp.headers;
    return resp.headers.filter(([k, v]) => k.toLowerCase().includes(q) || v.toLowerCase().includes(q));
  }, [resp, headerSearch]);

  if (!tab) return null;

  const handleCopyBody = async () => {
    if (!resp) return;
    try {
      await navigator.clipboard.writeText(bodyMode === 'pretty' ? prettyBody : resp.body_text);
      addToast('success', 'Response body copied to clipboard');
    } catch {
      addToast('error', 'Failed to copy to clipboard');
    }
  };

  const handleSaveBody = async () => {
    if (!resp) return;
    try {
      const ext = detectedLang === 'json' ? 'json' : detectedLang === 'html' ? 'html' : detectedLang === 'xml' ? 'xml' : 'txt';
      const res = await bridgeApi.saveResponseBody(resp.execution_id, `response.${ext}`);
      if (!res.cancelled && res.path) {
        addToast('success', `Saved response to ${res.path}`);
      }
    } catch (err) {
      addToast('error', err instanceof Error ? err.message : String(err));
    }
  };

  if (tab.isSending) {
    return (
      <section className="flex flex-col items-center justify-center h-full bg-slate-50/50 dark:bg-[#0d1017] text-slate-400 gap-2 p-6 text-xs">
        <Loader2 className="w-6 h-6 animate-spin text-orange-500" />
        <div className="font-medium text-slate-700 dark:text-slate-200">
          Sending request... ({tab.progressStage || 'working'})
        </div>
        {tab.progressBytes > 0 && <div className="font-mono">{formatBytes(tab.progressBytes)} received</div>}
      </section>
    );
  }

  if (!resp) {
    return (
      <section className="flex flex-col items-center justify-center h-full bg-slate-50/50 dark:bg-[#0d1017] text-slate-400 gap-2 p-6 text-xs">
        <div className="text-sm font-medium text-slate-600 dark:text-slate-300">No response yet</div>
        <div>
          Enter a URL and click <span className="text-orange-400 font-semibold">Send</span> or press{' '}
          <kbd className="font-mono px-1.5 py-0.5 rounded bg-slate-200 dark:bg-slate-800">Ctrl+Enter</kbd>
        </div>
      </section>
    );
  }

  const passedTests = resp.test_results.filter((t) => t.passed).length;
  const failedTests = resp.test_results.length - passedTests;
  const consoleLogs = resp.console_logs.length > 0 ? resp.console_logs : tab.liveLogs;

  return (
    <section className="flex flex-col h-full min-h-0 bg-white dark:bg-[#0f1117]">
      {/* Diagnostics Header */}
      <div className="px-2.5 py-2 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-1">
          {(
            [
              { id: 'body', label: 'Body' },
              { id: 'headers', label: 'Headers', count: resp.headers.length },
              { id: 'cookies', label: 'Cookies', count: resp.cookies.length },
              {
                id: 'tests',
                label: 'Test Results',
                testBadge: resp.test_results.length > 0 ? `${passedTests}/${resp.test_results.length}` : null,
                testFail: failedTests > 0,
              },
              { id: 'console', label: 'Console', count: consoleLogs.length },
            ] as {
              id: RespTab;
              label: string;
              count?: number;
              testBadge?: string | null;
              testFail?: boolean;
            }[]
          ).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setRespTab(t.id)}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded transition ${
                respTab === t.id
                  ? 'bg-orange-500/15 text-orange-500 font-medium'
                  : 'text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/60'
              }`}
            >
              <span>{t.label}</span>
              {t.count ? (
                <span className="text-[10px] font-mono px-1 rounded bg-slate-200 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                  {t.count}
                </span>
              ) : null}
              {t.testBadge ? (
                <span
                  className={`text-[10px] font-mono px-1.5 rounded-full ${
                    t.testFail ? 'bg-rose-500/20 text-rose-400' : 'bg-emerald-500/20 text-emerald-400'
                  }`}
                >
                  {t.testBadge}
                </span>
              ) : null}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2.5">
          {resp.cancelled ? (
            <span className="px-2 py-0.5 rounded border border-amber-500/30 bg-amber-500/15 text-amber-400 font-mono font-semibold">
              CANCELLED
            </span>
          ) : resp.error ? (
            <span className="px-2 py-0.5 rounded border border-rose-500/30 bg-rose-500/15 text-rose-400 font-mono font-semibold">
              ERROR
            </span>
          ) : (
            <span className={`px-2 py-0.5 rounded border font-mono font-semibold ${statusBadgeClass(resp.status_code)}`}>
              {resp.status_code} {resp.status_text}
            </span>
          )}

          {/* Timing Breakdown Tooltip */}
          <div
            className="relative inline-flex items-center gap-1 font-mono text-slate-600 dark:text-slate-300 cursor-default"
            onMouseEnter={() => setShowTimingTooltip(true)}
            onMouseLeave={() => setShowTimingTooltip(false)}
          >
            <Clock className="w-3.5 h-3.5 text-slate-400" />
            <span>{formatDuration(resp.timings.total_ms)}</span>
            {showTimingTooltip && (
              <div className="absolute right-0 top-full mt-1.5 w-52 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181b25] shadow-xl p-2.5 z-50 text-[11px] space-y-1">
                <div className="font-semibold text-slate-800 dark:text-slate-100 mb-1">Timing Breakdown</div>
                <div className="flex justify-between">
                  <span className="text-slate-400">TCP + DNS:</span>
                  <span>{resp.timings.tcp_ms !== null ? `${resp.timings.tcp_ms} ms` : 'reused / n/a'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">TLS Handshake:</span>
                  <span>{resp.timings.tls_ms !== null ? `${resp.timings.tls_ms} ms` : 'n/a'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">TTFB:</span>
                  <span>{resp.timings.ttfb_ms !== null ? `${resp.timings.ttfb_ms} ms` : 'n/a'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-400">Download:</span>
                  <span>{resp.timings.download_ms !== null ? `${resp.timings.download_ms} ms` : '0 ms'}</span>
                </div>
                <div className="flex justify-between border-t border-slate-200 dark:border-slate-800 pt-1 font-semibold">
                  <span>Total:</span>
                  <span>{resp.timings.total_ms} ms</span>
                </div>
              </div>
            )}
          </div>

          <span
            title={`Body: ${formatBytes(resp.total_bytes)} + Headers: ${formatBytes(resp.header_bytes)}`}
            className="font-mono text-slate-600 dark:text-slate-300"
          >
            {formatBytes(resp.total_bytes + resp.header_bytes)}
          </span>
        </div>
      </div>

      {/* Error or Truncation Banners */}
      {resp.error && (
        <div className="px-3 py-2 bg-rose-500/10 border-b border-rose-500/30 text-rose-400 text-xs font-mono break-all">
          {resp.error}
        </div>
      )}
      {resp.truncated && (
        <div className="px-3 py-1.5 bg-amber-500/10 border-b border-amber-500/30 text-amber-400 text-xs flex items-center gap-2">
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          <span>
            Large response ({formatBytes(resp.total_bytes)}): preview capped at 5 MB to keep the UI responsive. Use Save to File for the full payload.
          </span>
        </div>
      )}

      {/* Tab Content */}
      <div className="flex-1 min-h-0 p-2.5 overflow-hidden flex flex-col">
        {respTab === 'body' && (
          <div className="flex flex-col h-full gap-2">
            <div className="flex items-center justify-between text-xs">
              <div className="inline-flex rounded border border-slate-200 dark:border-slate-700 overflow-hidden">
                {(['pretty', 'raw', 'preview'] as BodyViewMode[]).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setBodyMode(m)}
                    className={`px-2.5 py-1 capitalize transition ${
                      bodyMode === m
                        ? 'bg-orange-500 text-white font-medium'
                        : 'bg-slate-50 dark:bg-[#171a24] text-slate-600 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-slate-800'
                    }`}
                  >
                    {m}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-[11px] font-mono text-slate-400 uppercase">{detectedLang}</span>
                <button
                  type="button"
                  onClick={() => void handleCopyBody()}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
                >
                  <Copy className="w-3 h-3" />
                  Copy
                </button>
                <button
                  type="button"
                  onClick={() => void handleSaveBody()}
                  className="inline-flex items-center gap-1 px-2 py-1 rounded border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-600 dark:text-slate-300"
                >
                  <Download className="w-3 h-3" />
                  Save
                </button>
              </div>
            </div>

            <div className="flex-1 min-h-0">
              {bodyMode === 'pretty' && (
                <CodeEditor value={prettyBody} language={detectedLang} theme={theme} readOnly />
              )}
              {bodyMode === 'raw' && (
                <CodeEditor value={resp.body_text} language="text" theme={theme} readOnly />
              )}
              {bodyMode === 'preview' && (
                <div className="h-full w-full border border-slate-200 dark:border-slate-800 rounded overflow-auto bg-white">
                  {resp.body_base64 && resp.content_type.toLowerCase().startsWith('image/') ? (
                    <div className="p-4 flex items-center justify-center">
                      <img
                        src={`data:${resp.content_type.split(';')[0]};base64,${resp.body_base64}`}
                        alt="Response preview"
                        className="max-w-full max-h-full object-contain"
                      />
                    </div>
                  ) : (
                    <iframe
                      title="Sandboxed Response Preview"
                      sandbox=""
                      srcDoc={resp.body_text}
                      className="w-full h-full border-0 bg-white"
                    />
                  )}
                </div>
              )}
            </div>
          </div>
        )}

        {respTab === 'headers' && (
          <div className="flex flex-col h-full gap-2 text-xs">
            <div className="relative max-w-xs">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                value={headerSearch}
                onChange={(e) => setHeaderSearch(e.target.value)}
                placeholder="Filter headers..."
                className="w-full pl-8 pr-2 py-1 rounded border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#1a1d27] focus:outline-none focus:border-orange-500"
              />
            </div>
            <div className="flex-1 overflow-auto border border-slate-200 dark:border-slate-800 rounded">
              <table className="w-full border-collapse">
                <thead className="sticky top-0 bg-slate-100 dark:bg-[#171a24] text-slate-500 border-b border-slate-200 dark:border-slate-800">
                  <tr>
                    <th className="p-2 text-left w-1/3">Header</th>
                    <th className="p-2 text-left">Value</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredHeaders.map(([k, v], i) => (
                    <tr key={`${k}-${i}`} className="border-b border-slate-200/70 dark:border-slate-800/70 font-mono text-[11px]">
                      <td className="p-2 font-semibold text-slate-800 dark:text-slate-200 break-all">{k}</td>
                      <td className="p-2 text-slate-600 dark:text-slate-300 break-all select-text">{v}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {respTab === 'cookies' && (
          <div className="flex-1 overflow-auto border border-slate-200 dark:border-slate-800 rounded text-xs">
            {resp.cookies.length === 0 ? (
              <div className="h-full flex items-center justify-center text-slate-400">No Set-Cookie headers in response.</div>
            ) : (
              <table className="w-full border-collapse font-mono text-[11px]">
                <thead className="sticky top-0 bg-slate-100 dark:bg-[#171a24] text-slate-500 border-b border-slate-200 dark:border-slate-800">
                  <tr>
                    <th className="p-2 text-left">Name</th>
                    <th className="p-2 text-left">Value</th>
                    <th className="p-2 text-left">Domain</th>
                    <th className="p-2 text-left">Path</th>
                    <th className="p-2 text-left">Expires / Max-Age</th>
                    <th className="p-2 text-center">HttpOnly</th>
                    <th className="p-2 text-center">Secure</th>
                    <th className="p-2 text-left">SameSite</th>
                  </tr>
                </thead>
                <tbody>
                  {resp.cookies.map((c, i) => (
                    <tr key={`${c.name}-${i}`} className="border-b border-slate-200/70 dark:border-slate-800/70">
                      <td className="p-2 font-semibold">{c.name}</td>
                      <td className="p-2 break-all select-text">{c.value}</td>
                      <td className="p-2">{c.domain || '-'}</td>
                      <td className="p-2">{c.path}</td>
                      <td className="p-2">{c.expires || c.max_age || 'Session'}</td>
                      <td className="p-2 text-center">{c.http_only ? 'Yes' : 'No'}</td>
                      <td className="p-2 text-center">{c.secure ? 'Yes' : 'No'}</td>
                      <td className="p-2">{c.same_site || '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {respTab === 'tests' && (
          <div className="flex-1 overflow-auto space-y-1.5 text-xs">
            {resp.test_results.length === 0 ? (
              <div className="h-full flex items-center justify-center text-slate-400">
                No pm.test() assertions executed for this request.
              </div>
            ) : (
              resp.test_results.map((t, i) => (
                <div
                  key={`${t.name}-${i}`}
                  className={`p-2.5 rounded border flex items-start gap-2.5 ${
                    t.passed
                      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                      : 'border-rose-500/30 bg-rose-500/10 text-rose-700 dark:text-rose-300'
                  }`}
                >
                  {t.passed ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" />
                  ) : (
                    <XCircle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
                  )}
                  <div className="min-w-0">
                    <div className="font-medium">{t.name}</div>
                    {t.error && <div className="mt-1 font-mono text-[11px] opacity-90 break-all">{t.error}</div>}
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {respTab === 'console' && (
          <div className="flex-1 overflow-auto border border-slate-200 dark:border-slate-800 rounded bg-slate-50 dark:bg-[#11141d] p-2 font-mono text-[11px] space-y-1">
            {consoleLogs.length === 0 ? (
              <div className="h-full flex items-center justify-center text-slate-400 font-sans text-xs">
                No console output captured. Use console.log/warn/error in scripts.
              </div>
            ) : (
              consoleLogs.map((entry, idx) => (
                <div
                  key={idx}
                  className={`flex items-start gap-2 px-1.5 py-1 rounded ${
                    entry.level === 'error'
                      ? 'bg-rose-500/10 text-rose-400'
                      : entry.level === 'warn'
                        ? 'bg-amber-500/10 text-amber-400'
                        : 'text-slate-700 dark:text-slate-200'
                  }`}
                >
                  <span className="uppercase text-[9px] px-1 py-0.5 rounded bg-slate-200 dark:bg-slate-800 text-slate-500 shrink-0">
                    {entry.source}
                  </span>
                  <span className="uppercase text-[9px] font-bold shrink-0 mt-0.5">{entry.level}</span>
                  <span className="whitespace-pre-wrap break-all select-text flex-1">{entry.message}</span>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </section>
  );
}
