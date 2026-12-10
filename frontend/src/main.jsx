import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { AuthProvider } from "./context/AuthContext";
import { ToastProvider } from "./components/Toast";
import { FileViewerProvider } from "./context/FileViewerContext";
import ErrorBoundary from "./components/ErrorBoundary";
import LaunchGate from "./components/LaunchScreen";
import "./utils/nativeSpeech";
import { startNativeBack } from "./utils/nativeBack";
import { setNativeFileAdapter } from "./utils/fileActions";
import "./index.css";

if (window.Capacitor?.isNativePlatform?.()) {                       // the app: a WebView cannot download or print, so files go through the share sheet
  import("./utils/nativeFiles").then((m) => setNativeFileAdapter(m.nativeFileAdapter)).catch((e) => console.warn("Native file saving could not be set up:", e?.message || e));
}

startNativeBack().catch((e) => console.warn("The Android back button could not be set up:", e?.message || e));

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <FileViewerProvider>
        <AuthProvider>
          <ErrorBoundary>
            <App />
          </ErrorBoundary>
          <LaunchGate />
        </AuthProvider>
        </FileViewerProvider>
      </ToastProvider>
    </BrowserRouter>
  </React.StrictMode>
);
