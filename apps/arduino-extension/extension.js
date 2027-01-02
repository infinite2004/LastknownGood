"use strict";
const vscode = require("vscode");
const {PROVIDER_ID, capture, rows, render} = require("./context");
const {makeReceipt, sameContext, descriptions, saveReceipt} = require("./diagnostic");
async function activate(context) {
  let api;
  let panel;
  let disposed = false;
  let diagnostic;
  let contextGeneration=0;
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
    getChildren: () => {
      const current = capture(api);
      const result = rows(current).map(([name,value]) => ({name,value}));
      result.push({name:"Review & save copied error",value:"Copy Output, then double-click",command:"lastknowngood.reviewOutput"});
      result.push({name:"Diagnose copied Arduino output",value:"Copy Output, then double-click", command:"lastknowngood.diagnoseOutput"});
      if (diagnostic && sameContext(diagnostic,current)) {
        result.push({name:"Copied output",value:descriptions[diagnostic.error_class][0] + " (copied log only)"});
        result.push({name:"Next check",value:descriptions[diagnostic.error_class][1]});
        result.push({name:"Save to LastKnownGood",value:"Double-click to review and queue",command:"lastknowngood.saveDiagnostic"});
      }
      return result;
    },
    getTreeItem: row => {
      const item = new vscode.TreeItem(row.name);
      item.description = row.value;
      item.tooltip = row.value;
      if (row.command) item.command = {command:row.command,title:row.name};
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
  const captureCopiedOutput = async (announce) => {
    diagnostic = undefined;
    refresh();
    try {
      const before = capture(api), generation = contextGeneration;
      // This is the only clipboard read, and only after the operator invokes it.
      const receipt = makeReceipt(before, await vscode.env.clipboard.readText());
      if (generation !== contextGeneration || !sameContext(receipt,capture(api))) throw Error("Arduino context changed. Copy the output again.");
      diagnostic = receipt;
      refresh();
      if (announce) await vscode.window.showInformationMessage(descriptions[receipt.error_class][0] + ". " + descriptions[receipt.error_class][1]);
      return receipt;
    } catch (error) { await vscode.window.showWarningMessage(error.message || "Cannot capture output."); return undefined; }
  };
  const reviewAndSave = async () => {
    const receipt = diagnostic, generation = contextGeneration;
    if (!receipt || !sameContext(receipt,capture(api))) {
      await vscode.window.showWarningMessage("Copy and diagnose output for the current Arduino sketch first.");
      return;
    }
    const approved = await vscode.window.showWarningMessage("Save copied Arduino output locally?", {
      modal:true, detail:"Classification: " + descriptions[receipt.error_class][0] + " (copied log only).\n" + descriptions[receipt.error_class][1] +
        "\nSketch: " + receipt.sketch_path + "\nBoard: " + receipt.board_fqbn + "\nReview the copied output below; remove sensitive data before saving. No AI transmission.\n\n" + receipt.output
    }, "Save to inbox");
    if (approved !== "Save to inbox" || generation !== contextGeneration || diagnostic !== receipt || !sameContext(receipt,capture(api))) return;
    try {
      saveReceipt(receipt);
      diagnostic = undefined;
      refresh();
      await vscode.window.showInformationMessage("Saved privately. In LastKnownGood, open the matching project > Toolchain > Import latest Arduino error.");
    } catch { await vscode.window.showErrorMessage("Could not save the private Arduino inbox receipt. Confirm the desktop is installed and the inbox is available."); }
  };
  context.subscriptions.push(vscode.commands.registerCommand("lastknowngood.diagnoseOutput", () => captureCopiedOutput(true)));
  context.subscriptions.push(vscode.commands.registerCommand("lastknowngood.saveDiagnostic", reviewAndSave));
  context.subscriptions.push(vscode.commands.registerCommand("lastknowngood.reviewOutput", async () => {
    if (await captureCopiedOutput(false)) await reviewAndSave();
  }));
  context.subscriptions.push({dispose(){disposed=true;panel?.dispose();}});
  try {
    const provider = vscode.extensions.getExtension(PROVIDER_ID);
    api = provider ? await provider.activate() : undefined;
    if (typeof api?.onDidChange !== "function") api = undefined;
    else {
      for (const property of ["sketchPath","fqbn","port","compileSummary"]) {
        try { context.subscriptions.push(api.onDidChange(property)(() => { contextGeneration++; diagnostic = undefined; refresh(); })); }
        catch { /* Alpha API may omit a property; the panel remains usable. */ }
      }
    }
  } catch { api = undefined; }
  refresh();
}
module.exports = {activate};
