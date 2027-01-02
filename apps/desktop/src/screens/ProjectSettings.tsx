import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { Component, PinAssignment, ProjectState } from "@shared/api";
import { useAddComponent, useAddPin, useBoards, useDeleteComponent, useDeletePin, useProjectState, useUpdateComponent, useUpdatePin, useUpdateProject } from "../api/hooks";
import { selectDirectory } from "../api/native";
import { describeError } from "../components/format";

function optionalNumber(value: FormDataEntryValue | null): number | null {
  return value === null || value === "" ? null : Number(value);
}
function optionalText(value: FormDataEntryValue | null): string | null {
  return typeof value === "string" && value.trim() ? value.trim() : null;
}

function Configuration({ state }: { state: ProjectState }) {
  const project = state.project;
  const boards = useBoards().data ?? [];
  const update = useUpdateProject(project.id);
  const [boardId, setBoardId] = useState(String(project.board_profile_id ?? ""));
  const [firmware, setFirmware] = useState(project.firmware_path ?? "");
  const [git, setGit] = useState(project.git_repository_path ?? "");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const choose = async (kind: "firmware" | "git") => {
    try {
      const path = await selectDirectory(kind);
      if (path) (kind === "firmware" ? setFirmware : setGit)(path);
    } catch (failure) { setError(describeError(failure)); }
  };
  return <section className="panel" aria-labelledby="configuration-title">
    <h2 id="configuration-title">Project configuration</h2>
    <p className="small dim">Changes create a project revision and cancel obsolete proposals. A running test still needs a result or cancellation. Relink moved folders here; files are never moved or edited.</p>
    <form className="form-grid" onSubmit={(event) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      setError(""); setMessage("");
      void update.mutateAsync({
        name: (optionalText(data.get("name")) ?? ""), description: optionalText(data.get("description")),
        board_profile_id: boardId ? Number(boardId) : null, power_source: optionalText(data.get("power")),
        firmware_path: firmware.trim() || null, git_repository_path: git.trim() || null,
        active_serial_port: optionalText(data.get("port")), baud_rate: optionalNumber(data.get("baud")),
      }).then(() => setMessage("Project configuration saved.")).catch((failure: unknown) => setError(describeError(failure)));
    }}>
      <label className="field">Project name<input name="name" defaultValue={project.name} required maxLength={200} /></label>
      <label className="field">Expected behavior / description<textarea name="description" defaultValue={project.description ?? ""} rows={3} /></label>
      <label className="field">Board<select name="board" value={boardId} onChange={(event) => setBoardId(event.target.value)}><option value="">Not selected</option>{boardId && !boards.some((board) => String(board.id) === boardId) && <option value={boardId}>{project.board_profile?.name ?? `Recorded board #${boardId}`}</option>}{boards.map((board) => <option key={board.id} value={board.id}>{board.name}</option>)}</select></label>
      <label className="field">Power source<input name="power" defaultValue={project.power_source ?? ""} maxLength={100} placeholder="USB 5V; board logic 3.3V" /></label>
      <div className="field"><label htmlFor="configuration-firmware">Firmware directory</label><div className="row"><input id="configuration-firmware" value={firmware} onChange={(e) => setFirmware(e.target.value)} /><button type="button" onClick={() => void choose("firmware")}>Choose firmware folder</button></div></div>
      <div className="field"><label htmlFor="configuration-git">Git directory</label><div className="row"><input id="configuration-git" value={git} onChange={(e) => setGit(e.target.value)} /><button type="button" onClick={() => void choose("git")}>Choose Git folder</button></div></div>
      <label className="field">Preferred serial port<input name="port" defaultValue={project.active_serial_port ?? ""} maxLength={200} /></label>
      <label className="field">Serial baud rate<input name="baud" type="number" min={300} max={4000000} defaultValue={project.baud_rate ?? ""} /></label>
      <p className="small dim">Disconnect serial before changing its saved port or baud. Use Serial Monitor to connect with the new settings.</p>
      {error && <p role="alert" className="err">{error}</p>}{message && <p role="status">{message}</p>}
      <button className="primary" disabled={update.isPending}>Save project configuration</button>
    </form>
  </section>;
}

function ComponentEditor({ projectId, component, onDone }: { projectId: number; component?: Component; onDone?: () => void }) {
  const add = useAddComponent(projectId);
  const update = useUpdateComponent(projectId);
  const remove = useDeleteComponent(projectId);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const pending = add.isPending || update.isPending || remove.isPending;
  const prefix = component ? `component-${component.id}` : "new-component";
  return <form className="form-grid" aria-label={component ? `Edit component ${component.model ?? component.type}` : "Add component"} onSubmit={(event) => {
    event.preventDefault(); const form = event.currentTarget; const data = new FormData(form);
    const body = { type: (optionalText(data.get("type")) ?? ""), manufacturer: optionalText(data.get("manufacturer")), model: optionalText(data.get("model")), quantity: Number(data.get("quantity")), voltage: optionalNumber(data.get("voltage")), notes: optionalText(data.get("notes")) };
    setError(""); setMessage("");
    void (component ? update.mutateAsync({ id: component.id, ...body }) : add.mutateAsync(body))
      .then(() => { if (!component) form.reset(); setMessage("Component saved."); onDone?.(); })
      .catch((failure: unknown) => setError(describeError(failure)));
  }}>
    <label className="field" htmlFor={`${prefix}-type`}>Component type<input id={`${prefix}-type`} name="type" defaultValue={component?.type ?? ""} required maxLength={60} /></label>
    <label className="field">Manufacturer<input name="manufacturer" defaultValue={component?.manufacturer ?? ""} maxLength={120} /></label>
    <label className="field">Model<input name="model" defaultValue={component?.model ?? ""} maxLength={200} /></label>
    <label className="field">Quantity<input name="quantity" type="number" required min={1} max={1000} defaultValue={component?.quantity ?? 1} /></label>
    <label className="field">Component voltage<input name="voltage" type="number" min={0} step="any" defaultValue={component?.voltage ?? ""} /></label>
    <label className="field">Component notes<textarea name="notes" defaultValue={component?.notes ?? ""} /></label>
    {error && <p role="alert" className="err">{error}</p>}{message && <p role="status">{message}</p>}
    <div className="row"><button disabled={pending}>{component ? "Save component" : "Add component"}</button>{component && <button type="button" className="danger" disabled={pending} onClick={() => setConfirmDelete(true)}>Remove component</button>}</div>
    {confirmDelete && component && <div className="callout warning"><p>Remove this component? Linked pins will remain without a component.</p><button type="button" disabled={pending} onClick={() => { setError(""); void remove.mutateAsync(component.id).catch((failure: unknown) => setError(describeError(failure))); }}>Confirm removal</button><button type="button" onClick={() => setConfirmDelete(false)}>Keep component</button></div>}
  </form>;
}

function PinEditor({ state, pin }: { state: ProjectState; pin?: PinAssignment }) {
  const add = useAddPin(state.project.id); const update = useUpdatePin(state.project.id); const remove = useDeletePin(state.project.id);
  const [error, setError] = useState(""); const [message, setMessage] = useState(""); const [confirmDelete, setConfirmDelete] = useState(false);
  const pending = add.isPending || update.isPending || remove.isPending;
  return <form className="form-grid" aria-label={pin ? `Edit pin ${pin.signal_name}` : "Add pin"} onSubmit={(event) => {
    event.preventDefault(); const form = event.currentTarget; const data = new FormData(form);
    const body = { signal_name: (optionalText(data.get("signal")) ?? ""), board_pin: (optionalText(data.get("pin")) ?? ""), component_id: optionalNumber(data.get("component")), direction: optionalText(data.get("direction")), voltage: optionalNumber(data.get("voltage")), notes: optionalText(data.get("notes")), verified: data.get("verified") === "on" };
    setError(""); setMessage("");
    void (pin ? update.mutateAsync({ id: pin.id, ...body }) : add.mutateAsync(body)).then(() => { if (!pin) form.reset(); setMessage("Pin saved."); }).catch((failure: unknown) => setError(describeError(failure)));
  }}>
    <label className="field">Signal name<input name="signal" defaultValue={pin?.signal_name ?? ""} required maxLength={60} /></label>
    <label className="field">Board pin<input name="pin" defaultValue={pin?.board_pin ?? ""} required maxLength={30} /></label>
    <label className="field">Connected component<select name="component" defaultValue={pin?.component_id ?? ""}><option value="">No component</option>{state.components.map((c) => <option key={c.id} value={c.id}>{c.type} {c.model}</option>)}</select></label>
    <label className="field">Direction<select name="direction" defaultValue={pin?.direction ?? ""}><option value="">Unknown</option><option value="input">Input</option><option value="output">Output</option><option value="bidirectional">Bidirectional</option></select></label>
    <label className="field">Pin voltage<input name="voltage" type="number" min={0} step="any" defaultValue={pin?.voltage ?? ""} /></label>
    <label className="field">Pin notes<textarea name="notes" defaultValue={pin?.notes ?? ""} /></label>
    <label><input name="verified" type="checkbox" defaultChecked={pin?.verified ?? false} /> I checked this assignment against my wiring</label>
    {error && <p role="alert" className="err">{error}</p>}{message && <p role="status">{message}</p>}
    <div className="row"><button disabled={pending}>{pin ? "Save pin" : "Add pin"}</button>{pin && <button type="button" className="danger" disabled={pending} onClick={() => setConfirmDelete(true)}>Remove pin</button>}</div>
    {confirmDelete && pin && <div className="callout warning"><p>Remove this pin assignment?</p><button type="button" disabled={pending} onClick={() => { setError(""); void remove.mutateAsync(pin.id).catch((failure: unknown) => setError(describeError(failure))); }}>Confirm pin removal</button><button type="button" onClick={() => setConfirmDelete(false)}>Keep pin</button></div>}
  </form>;
}

export function ProjectSettings() {
  const projectId = Number(useParams().projectId); const { data: state, error } = useProjectState(projectId);
  if (error) return <main className="page"><p role="alert">{describeError(error)}</p><Link to="/">Projects</Link></main>;
  if (!state) return <main className="page"><p role="status">Loading project configuration…</p></main>;
  return <main className="page"><div className="page-head"><h1>Project settings: {state.project.name}</h1><Link className="button" to={`/projects/${projectId}`}>Back to workspace</Link></div>
    <p className="small"><Link to={`/projects/${projectId}/setup`}>Open guided board context setup</Link> to review recorded configuration and add missing details.</p>
    <Configuration key={projectId} state={state} />
    <section className="panel" aria-labelledby="components-title"><h2 id="components-title">Components</h2>{state.components.map((component) => <details key={component.id}><summary>{component.type} {component.model} × {component.quantity}</summary><ComponentEditor projectId={projectId} component={component} /></details>)}<h3>Add a component</h3><ComponentEditor projectId={projectId} /></section>
    <section className="panel" aria-labelledby="pins-title"><h2 id="pins-title">Pin assignments</h2><p className="small dim">Record wiring with power disconnected. This record and a photograph do not measure continuity or voltage.</p>{state.pins.map((pin) => <details key={pin.id}><summary>{pin.signal_name} → {pin.board_pin}</summary><PinEditor state={state} pin={pin} /></details>)}<h3>Add a pin</h3><PinEditor state={state} /></section>
  </main>;
}
