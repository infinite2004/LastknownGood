import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { ProjectState } from "@shared/api";
import { useAddComponent, useAddPin, useBoards, useProjectState, useUpdateProject } from "../api/hooks";
import { describeError } from "../components/format";

const STEPS = ["Board & power", "Components", "Pin assignments", "Review"] as const;
const emptyComponent = { type: "", model: "", quantity: "1" };
const emptyPin = { signal: "", pin: "", component: "", verified: false };

function recordedBoard(state: ProjectState) {
  return { board: String(state.project.board_profile_id ?? ""), power: state.project.power_source ?? "" };
}

function BoardContextWizard({ state, refresh }: { state: ProjectState; refresh: () => Promise<ProjectState> }) {
  const project = state.project;
  const boards = useBoards();
  const update = useUpdateProject(project.id);
  const addComponent = useAddComponent(project.id);
  const addPin = useAddPin(project.id);
  const [step, setStep] = useState(0);
  const [base, setBase] = useState(() => recordedBoard(state));
  const [board, setBoard] = useState(base);
  const [component, setComponent] = useState(emptyComponent);
  const [pin, setPin] = useState(emptyPin);
  const [revision, setRevision] = useState(project.revision);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");
  const [mustRefresh, setMustRefresh] = useState(false);
  const inFlight = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => { heading.current?.closest("main")?.scrollTo?.({ top: 0 }); heading.current?.focus({ preventScroll: true }); }, [step]);
  const boardDirty = board.board !== base.board || board.power !== base.power;
  const componentDirty = component.type !== "" || component.model !== "" || component.quantity !== "1";
  const pinDirty = pin.signal !== "" || pin.pin !== "" || pin.component !== "" || pin.verified;
  const dirty = step === 0 ? boardDirty : step === 1 ? componentDirty : step === 2 && pinDirty;
  const stale = revision === undefined || project.revision !== revision;
  const canSave = !saving && !mustRefresh && !stale && dirty;
  const scopedComponents = state.components.filter((item) => item.project_id === project.id);
  const scopedPins = state.pins.filter((item) => item.project_id === project.id);
  const selectedBoard = boards.data?.find((item) => String(item.id) === board.board);
  const missing = [
    ...(!project.board_profile_id ? ["Board identification"] : []),
    ...(!project.power_source ? ["Power source"] : []),
    ...(!scopedComponents.length ? ["Component records"] : []),
    ...(!scopedPins.length ? ["Pin assignments"] : []),
    ...(scopedPins.some((item) => !item.verified) ? ["Wiring check for unconfirmed pins"] : []),
  ];

  const load = (next: ProjectState) => {
    const recorded = recordedBoard(next);
    setBase(recorded);
    setBoard(recorded);
    setComponent(emptyComponent);
    setPin(emptyPin);
    setRevision(next.project.revision);
    setMustRefresh(false);
  };

  const reload = async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    setSaving(true);
    setError("");
    setFeedback("");
    try {
      load(await refresh());
      setFeedback("Latest saved context loaded. Unsaved input discarded.");
    } catch (failure) {
      setError(describeError(failure));
    } finally {
      inFlight.current = false;
      setSaving(false);
    }
  };

  const save = async () => {
    if (!canSave || revision === undefined || inFlight.current) return;
    inFlight.current = true;
    setSaving(true);
    setError("");
    setFeedback("");
    let saved = false;
    try {
      if (step === 0) {
        const change = {
          expected_revision: revision,
          ...(board.board !== base.board ? { board_profile_id: board.board ? Number(board.board) : null } : {}),
          ...(board.power !== base.power ? { power_source: board.power.trim() || null } : {}),
        };
        await update.mutateAsync(change);
      } else if (step === 1) {
        await addComponent.mutateAsync({ expected_revision: revision, type: component.type.trim(), model: component.model.trim() || null, quantity: Number(component.quantity) });
      } else if (step === 2) {
        await addPin.mutateAsync({ expected_revision: revision, signal_name: pin.signal.trim(), board_pin: pin.pin.trim(), component_id: pin.component ? Number(pin.component) : null, verified: pin.verified });
      } else return;
      saved = true;
      // Never repeat an accepted create if the subsequent refresh fails.
      setComponent(emptyComponent);
      setPin(emptyPin);
      setBase(board);
      setFeedback("Record saved locally.");
      load(await refresh());
    } catch (failure) {
      setMustRefresh(true);
      setError(saved
        ? "The record was saved, but the latest context could not be loaded. Load saved context before continuing."
        : `${describeError(failure)} Check saved context before trying again; nothing will retry automatically.`);
    } finally {
      inFlight.current = false;
      setSaving(false);
    }
  };

  const move = (next: number) => {
    if (saving || dirty || mustRefresh) return;
    load(state);
    setFeedback("");
    setError("");
    setStep(next);
  };

  return (
    <main className="page board-setup">
      <div className="page-head">
        <div><span className="page-eyebrow small mono dim">BOARD CONTEXT / LOCAL RECORD</span><h1>{project.name}: guided setup</h1></div>
        {saving ? <span role="status">Saving or loading saved context…</span> : <Link className="button" to={`/projects/${project.id}`}>{dirty ? "Leave without saving draft" : "Open workspace"}</Link>}
      </div>
      <p className="small dim">Optional setup. Continue past any unknown items without saving. Existing records are preserved; each Save is explicit. Nothing connects to a device, opens a camera, or sends data to a provider.</p>
      <ol className="setup-steps" aria-label="Setup progress">
        {STEPS.map((label, index) => <li key={label} aria-current={step === index ? "step" : undefined} className={step === index ? "current" : ""}><span className="mono">0{index + 1}</span> {label}</li>)}
      </ol>
      <section className="panel setup-panel" aria-labelledby="setup-step-heading">
        <h2 className="setup-heading" id="setup-step-heading" ref={heading} tabIndex={-1}>Step {step + 1} of {STEPS.length}: {STEPS[step]}</h2>
        <p className="small dim mono">Project #{project.id} · saved revision {project.revision ?? "unknown"}</p>
        {(stale || mustRefresh) && <div className="callout warning">
          <p>Saved context needs to be refreshed before another change. Loading it discards this step's unsaved inputs.</p>
          <button type="button" disabled={saving} onClick={() => void reload()}>Load latest saved context</button>
        </div>}
        {step === 0 && (
          <form className="form-grid" aria-label="Record board and power" onSubmit={(e) => { e.preventDefault(); void save(); }}>
            <p>Choose the exact board label and record how you power it. Unknown is a valid answer.</p>
            <label className="field">Board model
              <select value={board.board} disabled={saving || boards.isError || boards.isLoading} onChange={(e) => setBoard({ ...board, board: e.target.value })}>
                <option value="">Unknown / not recorded</option>
                {boards.data?.map((item) => <option key={item.id} value={item.id}>{item.name}{!item.supported ? " (limited profile)" : ""}</option>)}
                {board.board && !selectedBoard && <option value={board.board}>Previously recorded board #{board.board}</option>}
              </select>
            </label>
            {boards.isError && <p role="alert">Board profiles unavailable. You may leave the board unchanged or retry later.</p>}
            {selectedBoard?.voltage_level != null && <p className="callout info small">Profile reference: {selectedBoard.voltage_level} V logic. This is documentation, not measured voltage or an instruction to connect power.</p>}
            <label className="field">Power source (owner recorded)<input value={board.power} disabled={saving} maxLength={100} placeholder="USB from laptop; unknown if unsure" onChange={(e) => setBoard({ ...board, power: e.target.value })} /></label>
            <p className="small dim">A blank field remains unresolved; no voltage, board identity, or wiring is automatically inferred.</p>
            <button type="submit" className="primary" disabled={!canSave}>Save board and power</button>
          </form>
        )}
        {step === 1 && (
          <>
            <p>Record components you can identify. Existing records stay unchanged. Use Project settings for detailed edits, measured values, or removal.</p>
            {scopedComponents.length ? <ul className="setup-records" aria-label="Saved components">{scopedComponents.map((item) => <li key={item.id}><strong>{item.type}</strong> {item.model || "Model not recorded"} · ×{item.quantity} <span className="small dim">Owner record</span></li>)}</ul> : <p className="small dim">No components recorded yet.</p>}
            <form className="form-grid" aria-label="Record component" onSubmit={(e) => { e.preventDefault(); void save(); }}>
              <label className="field">Component type<input required maxLength={60} value={component.type} disabled={saving} onChange={(e) => setComponent({ ...component, type: e.target.value })} placeholder="Display, sensor…" /></label>
              <label className="field">Model / label (optional)<input maxLength={200} value={component.model} disabled={saving} onChange={(e) => setComponent({ ...component, model: e.target.value })} /></label>
              <label className="field">Quantity<input type="number" min={1} max={1000} step={1} required value={component.quantity} disabled={saving} onChange={(e) => setComponent({ ...component, quantity: e.target.value })} /></label>
              <button type="submit" className="primary" disabled={!canSave || !component.type.trim() || !Number.isInteger(Number(component.quantity)) || Number(component.quantity) < 1 || Number(component.quantity) > 1000}>Save component</button>
            </form>
          </>
        )}
        {step === 2 && (
          <>
            <p>Record only known connections with the board disconnected from power. A visual check is not an electrical measurement.</p>
            {scopedPins.length ? <ul className="setup-records" aria-label="Saved pins">{scopedPins.map((item) => <li key={item.id}><strong>{item.signal_name}</strong> → <span className="mono">{item.board_pin}</span> · {item.verified ? "Owner checked wiring" : "Unconfirmed"}</li>)}</ul> : <p className="small dim">No pins recorded yet.</p>}
            <form className="form-grid" aria-label="Record pin assignment" onSubmit={(e) => { e.preventDefault(); void save(); }}>
              <label className="field">Signal name<input required maxLength={60} value={pin.signal} disabled={saving} onChange={(e) => setPin({ ...pin, signal: e.target.value, verified: false })} /></label>
              <label className="field">Board pin label<input required maxLength={30} value={pin.pin} disabled={saving} onChange={(e) => setPin({ ...pin, pin: e.target.value, verified: false })} /></label>
              <label className="field">Connected component<select value={pin.component} disabled={saving} onChange={(e) => setPin({ ...pin, component: e.target.value, verified: false })}><option value="">Unknown / no component</option>{scopedComponents.map((item) => <option key={item.id} value={item.id}>{item.type} {item.model}</option>)}</select></label>
              <label className="check"><input type="checkbox" checked={pin.verified} disabled={saving} onChange={(e) => setPin({ ...pin, verified: e.target.checked })} /> I personally checked this signal and pin label against the physical wiring.</label>
              <p className="small dim">Unchecked means unconfirmed, not incorrect. No continuity, direction or voltage is assumed.</p>
              <button type="submit" className="primary" disabled={!canSave || !pin.signal.trim() || !pin.pin.trim() || (Boolean(pin.component) && !scopedComponents.some((item) => String(item.id) === pin.component))}>Save pin assignment</button>
            </form>
          </>
        )}
        {step === 3 && (
          <>
            <p>Review the persisted, owner-recorded context before debugging. Unresolved details are allowed; they are not proof that a circuit is safe or complete.</p>
            <dl className="readout">
              <dt>Board</dt><dd>{project.board_profile?.name ?? "Not recorded"}</dd>
              <dt>Power</dt><dd>{project.power_source ?? "Not recorded"}</dd>
              <dt>Components</dt><dd>{scopedComponents.length} recorded</dd>
              <dt>Pins</dt><dd>{scopedPins.length} recorded · {scopedPins.filter((item) => item.verified).length} owner checked</dd>
              <dt>Firmware context</dt><dd>{project.firmware_path ? "Local folder linked (read-only)" : "Not linked"}</dd>
              <dt>Serial context</dt><dd>{state.serial_connected ? "Existing connection active" : "Not connected"}</dd>
              <dt>Evidence</dt><dd>{state.evidence_count} local item(s)</dd>
            </dl>
            {missing.length > 0 ? <div className="callout warning"><strong>Still unresolved</strong><ul>{missing.map((item) => <li key={item}>{item}</li>)}</ul></div> : <p className="callout info">Core context recorded. Electrical behavior and actual measurements remain unverified.</p>}
            <p className="small dim">You can add evidence or report a symptom in Workspace. Any diagnosis requires separate context review.</p>
            <Link className="button primary" to={`/projects/${project.id}`}>Finish setup and open workspace</Link>
          </>
        )}
        {error && <p role="alert" className="callout error">{error}</p>}
        {feedback && <p role="status" className="callout info">{feedback}</p>}
        {dirty && !mustRefresh && <p className="small dim">Unsaved inputs. Save or discard before moving to another step.</p>}
        <div className="row setup-actions">
          {step > 0 && <button type="button" disabled={saving || dirty || mustRefresh} onClick={() => move(step - 1)}>Back</button>}
          {dirty && !mustRefresh && !stale && <button type="button" disabled={saving} onClick={() => void reload()}>Discard unsaved inputs</button>}
          {step < STEPS.length - 1 && <button type="button" disabled={saving || dirty || mustRefresh || stale} onClick={() => move(step + 1)}>{step === 0 ? "Continue to components" : step === 1 ? "Continue to pin assignments" : "Review saved context"}</button>}
          <Link to={`/projects/${project.id}/settings`}>Full project settings</Link>
        </div>
      </section>
    </main>
  );
}

function ProjectSetupRoute({ projectId }: { projectId: number }) {
  const query = useProjectState(projectId);
  if (query.error && !query.data) return <main className="page"><p role="alert">{describeError(query.error)}</p><Link to="/">Projects</Link></main>;
  if (!query.data) return <main className="page"><p role="status">Loading saved board context…</p></main>;
  if (query.data.project.id !== projectId) return <main className="page"><p role="alert">Project context does not match this route.</p><Link to="/">Projects</Link></main>;
  return <BoardContextWizard state={query.data} refresh={async () => {
    const next = await query.refetch();
    if (next.error) throw next.error;
    if (!next.data || next.data.project.id !== projectId) throw new Error("Could not load this project's saved context.");
    return next.data;
  }} />;
}

export function BoardContextSetup() {
  const projectId = Number(useParams().projectId);
  if (!Number.isSafeInteger(projectId) || projectId <= 0) return <main className="page"><p role="alert">Invalid project link.</p><Link to="/">Projects</Link></main>;
  return <ProjectSetupRoute key={projectId} projectId={projectId} />;
}
