export function Help() {
  return (
    <main className="page">
      <div className="page-head">
        <h1>How LastKnownGood works</h1>
      </div>

      <section className="panel-section">
        <h3>The loop</h3>
        <ol>
          <li>Report a symptom — what the device is doing wrong, in your own words.</li>
          <li>Collect evidence — connect the serial monitor, upload photos of wiring, logs, or schematics.</li>
          <li>Run diagnosis — you get ranked hypotheses with confidence and the evidence behind each one.</li>
          <li>Run one test — a single reversible change with step-by-step instructions and expected outcomes.</li>
          <li>Record the result — the diagnosis updates based on what actually happened.</li>
          <li>Repeat until it works, then mark the project as working and save a known-good checkpoint.</li>
        </ol>
      </section>

      <section className="panel-section section-gap">
        <h3>Why one test at a time?</h3>
        <p className="small">
          Changing several things at once is how debugging sessions turn into mystery states nobody can reproduce.
          LastKnownGood enforces one change per test and snapshots the state before you start, so every step is
          reversible and every result actually tells you something.
        </p>
      </section>

      <section className="panel-section section-gap">
        <h3>Risk levels</h3>
        <p className="small">
          <span className="badge risk-low">Low risk</span> — safe to do right away, like checking a wire or reading a
          datasheet value.
        </p>
        <p className="small">
          <span className="badge risk-caution">Caution</span> — requires your explicit confirmation, and the first step
          is always powering the device off.
        </p>
        <p className="small">
          <span className="badge risk-blocked">Blocked</span> — anything involving mains voltage, bypassing fuses or
          interlocks, or other dangerous work. These are never suggested and never allowed, full stop. That's a job for
          a qualified person, not an app.
        </p>
      </section>

      <section className="panel-section section-gap">
        <h3>No hardware handy?</h3>
        <p className="small">
          Pick the <span className="mono">FAKE-ESP32</span> port in the serial monitor to stream a simulated boot log —
          useful for trying the workflow or the bundled "Frozen E-Ink Display" demo project.
        </p>
      </section>
    </main>
  );
}
