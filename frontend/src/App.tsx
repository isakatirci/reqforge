/**
 * Main ReqForge 3-pane resizable workbench with modular SidebarModules,
 * horizontal/vertical split toggle, and global keyboard shortcuts.
 */
import { useEffect, useMemo, useRef, useState } from 'react';
import { FolderKanban, Globe2, History as HistoryIcon } from 'lucide-react';
import { useWorkbenchStore } from './store/useWorkbenchStore';
import { TopBar } from './components/TopBar';
import { ActivityBar } from './components/ActivityBar';
import { SidebarCollections } from './components/SidebarCollections';
import { SidebarEnvironments, EnvironmentEditorPane } from './components/SidebarEnvironments';
import { SidebarHistory } from './components/SidebarHistory';
import { TabBar } from './components/TabBar';
import { RequestBuilder } from './components/RequestBuilder';
import { ResponseViewer } from './components/ResponseViewer';
import { CollectionFolderModal } from './components/CollectionFolderModal';
import { ImportModal, SaveRequestModal, CurlExportModal } from './components/ImportExportModal';
import { CommandPalette } from './components/CommandPalette';
import { ToastContainer } from './components/ToastContainer';
import type { SidebarModule } from './types/contracts';

export default function App() {
  const hydrate = useWorkbenchStore((s) => s.hydrate);
  const activeSidebar = useWorkbenchStore((s) => s.activeSidebar);
  const setActiveSidebar = useWorkbenchStore((s) => s.setActiveSidebar);
  const layout = useWorkbenchStore((s) => s.settings.layout);
  const editingEnvTarget = useWorkbenchStore((s) => s.editingEnvTarget);

  const [sidebarWidth, setSidebarWidth] = useState(272);
  const [splitRatio, setSplitRatio] = useState(0.5); // Request / Response ratio
  const workAreaRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    void hydrate();
  }, [hydrate]);

  // Global keyboard shortcuts: Ctrl+Enter (Send), Ctrl+S (Save), Ctrl+T (New Tab), Ctrl+W (Close Tab), Ctrl+K (Quick Search)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const mod = e.ctrlKey || e.metaKey;
      if (!mod) return;
      const key = e.key.toLowerCase();
      const store = useWorkbenchStore.getState();

      if (key === 'enter') {
        e.preventDefault();
        void store.sendActiveRequest();
      } else if (key === 's') {
        e.preventDefault();
        void store.saveActiveRequest();
      } else if (key === 't') {
        e.preventDefault();
        store.openNewTab();
      } else if (key === 'w') {
        e.preventDefault();
        if (store.activeTabId) store.closeTab(store.activeTabId);
      } else if (key === 'k') {
        e.preventDefault();
        store.setCommandPaletteOpen(!store.commandPaletteOpen);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const sidebarModules: SidebarModule[] = useMemo(
    () => [
      {
        id: 'collections',
        label: 'Collections',
        icon: <FolderKanban className="w-4 h-4" />,
        render: () => <SidebarCollections />,
      },
      {
        id: 'environments',
        label: 'Environments & Globals',
        icon: <Globe2 className="w-4 h-4" />,
        render: () => <SidebarEnvironments />,
      },
      {
        id: 'history',
        label: 'History',
        icon: <HistoryIcon className="w-4 h-4" />,
        render: () => <SidebarHistory />,
      },
    ],
    [],
  );

  const activeModule = sidebarModules.find((m) => m.id === activeSidebar) || sidebarModules[0];

  const startSidebarResize = (e: React.MouseEvent) => {
    e.preventDefault();
    const startX = e.clientX;
    const startW = sidebarWidth;
    const onMove = (me: MouseEvent) => {
      setSidebarWidth(Math.max(200, Math.min(480, startW + (me.clientX - startX))));
    };
    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  };

  const startSplitResize = (e: React.MouseEvent) => {
    e.preventDefault();
    const el = workAreaRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const onMove = (me: MouseEvent) => {
      if (layout === 'vertical') {
        const next = (me.clientX - rect.left) / rect.width;
        setSplitRatio(Math.max(0.25, Math.min(0.75, next)));
      } else {
        const next = (me.clientY - rect.top) / rect.height;
        setSplitRatio(Math.max(0.25, Math.min(0.75, next)));
      }
    };
    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  };

  return (
    <div className="h-full w-full flex flex-col bg-white dark:bg-[#0f1117] text-slate-900 dark:text-slate-100">
      <TopBar />

      <div className="flex-1 min-h-0 flex">
        <ActivityBar modules={sidebarModules} activeId={activeModule.id} onSelect={setActiveSidebar} />

        {/* Resizable Sidebar Pane */}
        <div style={{ width: sidebarWidth }} className="shrink-0 h-full overflow-hidden border-r border-slate-200 dark:border-slate-800">
          {activeModule.render()}
        </div>

        {/* Sidebar Drag Handle */}
        <div
          onMouseDown={startSidebarResize}
          className="w-1 shrink-0 cursor-col-resize bg-transparent hover:bg-orange-500/60 transition"
          title="Drag to resize sidebar"
        />

        {/* Right Workbench Pane */}
        <main className="flex-1 min-w-0 flex flex-col h-full">
          <TabBar />

          {editingEnvTarget ? (
            <div className="flex-1 min-h-0">
              <EnvironmentEditorPane />
            </div>
          ) : (
            <div
              ref={workAreaRef}
              className={`flex-1 min-h-0 flex ${layout === 'vertical' ? 'flex-row' : 'flex-col'}`}
            >
              <div
                style={layout === 'vertical' ? { width: `${splitRatio * 100}%` } : { height: `${splitRatio * 100}%` }}
                className="min-w-0 min-h-0 overflow-hidden"
              >
                <RequestBuilder />
              </div>

              <div
                onMouseDown={startSplitResize}
                className={`shrink-0 bg-slate-200 dark:bg-slate-800 hover:bg-orange-500/70 transition ${
                  layout === 'vertical' ? 'w-1 cursor-col-resize' : 'h-1 cursor-row-resize'
                }`}
                title="Drag to resize split"
              />

              <div className="flex-1 min-w-0 min-h-0 overflow-hidden">
                <ResponseViewer />
              </div>
            </div>
          )}
        </main>
      </div>

      <CollectionFolderModal />
      <ImportModal />
      <SaveRequestModal />
      <CurlExportModal />
      <CommandPalette />
      <ToastContainer />
    </div>
  );
}
