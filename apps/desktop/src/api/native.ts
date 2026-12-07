declare global {
  interface Window {
    __TAURI__?: {
      core: {
        invoke<T>(command: string, arguments_?: Record<string, unknown>): Promise<T>;
      };
    };
  }
}

export async function selectDirectory(kind: "firmware" | "git" | "capture"): Promise<string | null> {
  const tauri = window.__TAURI__;
  if (!tauri) return null;
  return tauri.core.invoke<string | null>("select_directory", { kind });
}

export async function selectDataImport(): Promise<string | null> {
  const tauri = window.__TAURI__;
  if (!tauri) return null;
  return tauri.core.invoke<string | null>("select_data_import");
}

export async function importDataArchive(archive: string, confirmation: string): Promise<string> {
  const tauri = window.__TAURI__;
  if (!tauri) throw new Error("Full-data import is available in the packaged macOS application.");
  return tauri.core.invoke<string>("run_recovery_action", { action: "import", confirmation, archive });
}
