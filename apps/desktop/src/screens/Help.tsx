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
          <li>Review the exact context and explicitly request a diagnosis. Hypotheses and confidence are not verified measurements.</li>
          <li>Review one manual observation, its prerequisites and expected outcomes. The app does not perform physical work.</li>
          <li>Record the result — the diagnosis updates based on what actually happened.</li>
          <li>Repeat until it works, then mark the project as working and save a known-good checkpoint.</li>
        </ol>
      </section>

      <section className="panel-section section-gap">
        <h3>Why one test at a time?</h3>
        <p className="small">
          Changing several things at once is how debugging sessions turn into mystery states nobody can reproduce.
          LastKnownGood records context before an observation. That snapshot does not prove a physical change was made or reverse it automatically. Mark uncertain results inconclusive.
        </p>
      </section>

      <section className="panel-section section-gap">
        <h3>Risk levels</h3>
        <p className="small">
          <span className="badge risk-low">Low risk</span> — review prerequisites first, like checking a wire or reading a
          datasheet value.
        </p>
        <p className="small">
          <span className="badge risk-caution">Caution</span> — requires explicit confirmation of the stated precautions. The app cannot verify that power is disconnected.
        </p>
        <p className="small">
          <span className="badge risk-blocked">Blocked</span> — anything involving mains voltage, bypassing fuses or
          interlocks, or other dangerous work. The app blocks these actions. That's a job for
          a qualified person, not an app.
        </p>
      </section>

      <section className="panel-section section-gap">
        <h3>No hardware handy?</h3>
        <p className="small">
          Pick the <span className="mono">FAKE-ESP32</span> port in the serial monitor to stream a simulated boot log —
          simulated output does not verify your hardware. Useful for trying the workflow or the bundled "Frozen E-Ink Display" demo project.
        </p>
      </section>
    </main>
  );
}
