// useFileViewer().open(source, { title }): opens the in-app viewer at once. `source` is a file that is already here or a function that fetches it.
// The provider also turns notices from the file layer ("printing is not available here") into toasts, so nothing the layer cannot do is ever silent.
import { createContext, lazy, Suspense, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useToast } from "../components/Toast";
import { NOTICE_EVENT } from "../utils/fileActions";

const FileViewer = lazy(() => import("../components/FileViewer"));
const Ctx = createContext({ open: () => {} });
export const useFileViewer = () => useContext(Ctx);

export function FileViewerProvider({ children }) {
  const toast = useToast();
  const [view, setView] = useState(null);
  const open = useCallback((source, { title } = {}) => setView({ id: Date.now(), source, title }), []);
  const close = useCallback(() => setView(null), []);
  const value = useMemo(() => ({ open, close }), [open, close]);

  useEffect(() => {
    const onNotice = (e) => toast(e.detail?.message || "Something went wrong.", e.detail?.type === "success" ? "success" : "error");
    window.addEventListener(NOTICE_EVENT, onNotice);
    return () => window.removeEventListener(NOTICE_EVENT, onNotice);
  }, [toast]);

  return (
    <Ctx.Provider value={value}>
      {children}
      {view && <Suspense fallback={null}><FileViewer key={view.id} title={view.title} source={view.source} onClose={close} /></Suspense>}
    </Ctx.Provider>
  );
}
