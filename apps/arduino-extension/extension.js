"use strict";
const vscode = require("vscode");
const {PROVIDER_ID, capture, rows, render} = require("./context");
async function activate(context) {
  let api;
  let panel;
  let disposed = false;
  const emitter = new vscode.EventEmitter();
  context.subscriptions.push(emitter);
  const status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 10);
  context.subscriptions.push(status);
  status.command = "lastknowngood.openBench";
  const refresh = () => {
    if (disposed) return;
    const current = capture(api);
    status.text = current.provider_available ? "$(checklist) LKG Bench" : "$(circle-slash) LKG Bench";
    status.tooltip = current.sketch ? `LastKnownGood · ${current.sketch}` : "LastKnownGood Bench";
    status.show();
    emitter.fire(undefined);
    if (panel) panel.webview.html = render(current);
  };
  const tree = {
    onDidChangeTreeData: emitter.event,
    getChildren: () => rows(capture(api)).map(([name,value]) => ({name,value})),
    getTreeItem: row => {
      const item = new vscode.TreeItem(row.name);
      item.description = row.value;
      item.tooltip = row.value;
      return item;
    }
  };
  context.subscriptions.push(vscode.window.registerTreeDataProvider("lkgBench", tree));
  context.subscriptions.push(vscode.commands.registerCommand("lastknowngood.openBench", () => {
    if (!panel) {
      panel = vscode.window.createWebviewPanel("lkgBenchPanel", "LastKnownGood Bench",
        vscode.ViewColumn.Beside, {enableScripts:false, localResourceRoots:[]});
      panel.onDidDispose(() => { panel = undefined; }, null, context.subscriptions);
    } else panel.reveal(vscode.ViewColumn.Beside, true);
    refresh();
  }));
  context.subscriptions.push(vscode.commands.registerCommand("lastknowngood.exportContext", async () => {
    const current = capture(api);
    if (!current.provider_available || !current.sketch_path) {
      await vscode.window.showWarningMessage("LastKnownGood: no active Arduino IDE sketch context.");
      return;
    }
    const target = await vscode.window.showSaveDialog({
      filters: {"JSON":["json"]}, saveLabel:"Save local bench evidence"
    });
    if (!target || target.scheme !== "file") return;
    // Do not overwrite project source or a directory; the file picker remains explicit.
    if (!target.fsPath.toLowerCase().endsWith(".json")) {
      await vscode.window.showWarningMessage("Choose a .json destination for bench evidence.");
      return;
    }
    try {
      await vscode.workspace.fs.writeFile(target, Buffer.from(JSON.stringify(current, null, 2) + "\n", "utf8"));
      await vscode.window.showInformationMessage("Bench context saved locally. Attach it to the matching project in LastKnownGood.");
    } catch {
      await vscode.window.showErrorMessage("LastKnownGood could not save the local context file.");
    }
  }));
  context.subscriptions.push({dispose(){disposed=true;panel?.dispose();}});
  try {
    const provider = vscode.extensions.getExtension(PROVIDER_ID);
    api = provider ? await provider.activate() : undefined;
    if (typeof api?.onDidChange !== "function") api = undefined;
    else {
      for (const property of ["sketchPath","fqbn","port","compileSummary"]) {
        try { context.subscriptions.push(api.onDidChange(property)(refresh)); }
        catch { /* Alpha API may omit a property; the panel remains usable. */ }
      }
    }
  } catch { api = undefined; }
  refresh();
}
module.exports = {activate};
