/** IDs in links are public local record identifiers, never authority to send data. */
export function snapshotPath(projectId: number, conversationId: number, versionId: number, digest?: string | null): string {
  const path = `/projects/${projectId}/assistant/conversations/${conversationId}/context-versions/${versionId}`;
  return digest ? `${path}?digest=${encodeURIComponent(digest)}` : path;
}

export function positiveRouteId(raw: string | undefined): number | null {
  if (!raw || !/^[1-9]\d*$/.test(raw)) return null;
  const value = Number(raw);
  return Number.isSafeInteger(value) && value > 0 ? value : null;
}
