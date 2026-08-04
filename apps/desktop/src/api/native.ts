declare global {
  interface Window {
    __TAURI__?: {
      core: {
        invoke<T>(command: string, arguments_?: Record<string, unknown>): Promise<T>;
      };
    };
  }
}

export async function selectDirectory(kind: "firmware" | "git"): Promise<string | null> {
  const tauri = window.__TAURI__;
  if (!tauri) return null;
  return tauri.core.invoke<string | null>("select_directory", { kind });
}
