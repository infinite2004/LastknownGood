/** Non-sensitive, per-install UI preference; never stores keys, logs or evidence. */
const KEY = "lkg.bench-start.v1";
export function readBenchPreference(): number | null {
  try {
    const raw=localStorage.getItem(KEY);
    if (!raw || !/^[1-9]\d*$/.test(raw)) return null;
    const id=Number(raw);
    return Number.isSafeInteger(id) ? id : null;
  } catch { return null; }
}
export function writeBenchPreference(projectId: number|null): boolean {
  try {
    if(projectId===null){localStorage.removeItem(KEY);return true;}
    if(!Number.isSafeInteger(projectId)||projectId<1)return false;
    localStorage.setItem(KEY,String(projectId));return true;
  } catch {return false;}
}
