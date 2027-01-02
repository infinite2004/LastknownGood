"use strict";
const path = require("node:path");
const PROVIDER_ID = "dankeboy36.vscode-arduino-api";
const LIMIT = 1024;
function safeString(value, max = LIMIT) {
  return typeof value === "string" && value.length > 0 && value.length <= max &&
    !/[\x00-\x1f\x7f]/.test(value) ? value : null;
}
function capture(api, options = {}) {
  const sketchPath = safeString(api?.sketchPath);
  const fqbn = safeString(api?.fqbn, 256);
  const port = safeString(api?.port?.address, 256);
  const summary = api?.compileSummary;
  const buildPath = safeString(summary?.buildPath);
  const reportedSections = Array.isArray(summary?.executableSectionsSize)
    ? summary.executableSectionsSize.slice(0, 32).flatMap(s => {
      const name = safeString(s?.name, 80);
      const size = s?.size;
      const maxSize = s?.maxSize;
      return name && Number.isSafeInteger(size) && size >= 0
        ? [{name, size, max_size: Number.isSafeInteger(maxSize) && maxSize >= 0 ? maxSize : null}]
        : [];
    }) : [];
  return {
    format: "lkg-arduino-context-v1",
    origin: "arduino-ide-extension",
    captured_at: options.now || new Date().toISOString(),
    provider_api: PROVIDER_ID,
    provider_available: Boolean(api),
    sketch: sketchPath ? path.basename(sketchPath) : null,
    sketch_path: sketchPath,
    board_fqbn: fqbn,
    selected_port: port,
    compilation_summary: buildPath || reportedSections.length ? {
      available: true,
      sections: reportedSections,
      scope: "IDE-reported latest summary; not a fresh compile, upload or hardware test."
    } : null,
    scope: "Operator-saved IDE context, not an attested build result. No source contents or build logs captured."
  };
}
function rows(context) {
  return [
    ["Arduino connection", context.provider_available ? "IDE API connected" : "IDE API unavailable"],
    ["Sketch", context.sketch || "No active sketch"],
    ["Board", context.board_fqbn || "Select board in Arduino"],
    ["Port", context.selected_port || "No selected port"],
    ["Build context", context.compilation_summary ? "IDE summary available (unverified freshness)" : "No IDE summary available"],
    ["Next step", "Verify or Upload in Arduino as usual"],
    ["Evidence", "Save Bench Context to attach locally in LastKnownGood"]
  ];
}
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
}
function render(context) {
  const entries = rows(context).map(([name,value]) => `<div class="row"><dt>${escapeHtml(name)}</dt><dd>${escapeHtml(value)}</dd></div>`).join("");
  return `<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><style>
body{font-family:var(--vscode-font-family,system-ui);color:var(--vscode-foreground);background:var(--vscode-editor-background);padding:22px;max-width:650px}h1{font-size:20px;margin:4px 0}p{line-height:1.6;opacity:.85}dl{margin:18px 0}.row{border-bottom:1px solid var(--vscode-panel-border,#7775);padding:12px 0}dt{font-size:11px;text-transform:uppercase;letter-spacing:.08em;opacity:.7}dd{margin:5px 0 0;overflow-wrap:anywhere}small{opacity:.8}</style></head><body><small>LOCAL BENCH / LIVE IDE CONTEXT</small><h1>LastKnownGood</h1><p>Continue working in Arduino. This panel follows the IDE's selected sketch, board and port.</p><dl>${entries}</dl><p>Choose <b>LastKnownGood: Save Bench Context</b> from the command palette to save a local evidence file. A build summary is not proof that the device works.</p></body></html>`;
}
module.exports = {PROVIDER_ID, capture, rows, render};
