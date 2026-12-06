/**
 * Non-intrusive toast notifications.
 */
import { X, CheckCircle2, AlertCircle, Info } from 'lucide-react';
import { useWorkbenchStore } from '../store/useWorkbenchStore';

export function ToastContainer() {
  const toasts = useWorkbenchStore((s) => s.toasts);
  const dismissToast = useWorkbenchStore((s) => s.dismissToast);

  if (toasts.length === 0) return null;

  return (
    <div className="fixed bottom-3 right-3 z-50 flex flex-col gap-1.5 max-w-sm">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`flex items-center gap-2 px-3 py-2 rounded-lg border shadow-lg text-xs ${
            t.level === 'success'
              ? 'bg-emerald-950/90 border-emerald-500/40 text-emerald-200'
              : t.level === 'error'
                ? 'bg-rose-950/90 border-rose-500/40 text-rose-200'
                : 'bg-slate-900/95 border-slate-700 text-slate-200'
          }`}
        >
          {t.level === 'success' ? (
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
          ) : t.level === 'error' ? (
            <AlertCircle className="w-3.5 h-3.5 text-rose-400 shrink-0" />
          ) : (
            <Info className="w-3.5 h-3.5 text-sky-400 shrink-0" />
          )}
          <span className="flex-1 break-words">{t.message}</span>
          <button type="button" onClick={() => dismissToast(t.id)} className="opacity-70 hover:opacity-100">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      ))}
    </div>
  );
}
