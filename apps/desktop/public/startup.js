const title = document.querySelector("#title");
const message = document.querySelector("#message");
const progress = document.querySelector("#progress");
const details = document.querySelector("#details");
const actions = document.querySelector("#actions");
const result = document.querySelector("#result");
const buttons = [...document.querySelectorAll("button")];

const labels = {
  preparing_directories: "Preparing private storage",
  acquiring_instance_lock: "Checking for another instance",
  checking_database: "Checking your database",
  backing_up: "Creating a recovery backup",
  migrating_database: "Upgrading your database",
  seeding_reference_data: "Loading hardware profiles",
  restoring_watchers: "Restoring firmware watchers",
  ready: "Workspace ready",
  failed: "LastKnownGood could not start",
};

window.setStartupState = (state) => {
  const failed = state.phase === "failed";
  title.textContent = labels[state.phase] || (failed ? "LastKnownGood could not start" : "Starting your local workspace");
  message.textContent = state.message || "Waiting for the local backend…";
  progress.classList.toggle("failed", failed);
  details.hidden = !failed;
  actions.hidden = !failed;
  document.querySelector("#error-code").textContent = state.error_code || "startup_failed";
  document.querySelector("#data-path").textContent = state.data_path || "Unavailable";
  document.querySelector("#log-path").textContent = state.log_path || "Unavailable";
};

async function invoke(command, arguments_ = {}) {
  buttons.forEach((button) => { button.disabled = true; });
  result.textContent = "Working…";
  try {
    const response = await window.__TAURI__.core.invoke(command, arguments_);
    result.textContent = typeof response === "string" ? response : "Action completed.";
  } catch (error) {
    result.textContent = `Could not complete the action: ${String(error)}`;
  } finally {
    buttons.forEach((button) => { button.disabled = false; });
  }
}

document.querySelector('[data-action="retry"]').addEventListener("click", () => invoke("retry_backend"));
document.querySelector('[data-action="open-logs"]').addEventListener("click", () => invoke("open_logs"));
document.querySelector('[data-action="open-data"]').addEventListener("click", () => invoke("open_data_folder"));
document.querySelector('[data-action="restore"]').addEventListener("click", () => invoke("run_recovery_action", { action: "restore-latest", confirmation: "" }));
document.querySelector('[data-action="export"]').addEventListener("click", () => invoke("run_recovery_action", { action: "export", confirmation: "" }));
document.querySelector('[data-action="reset"]').addEventListener("click", () => {
  const confirmation = window.prompt("Safe reset preserves the current data folder under a timestamped name. Type RESET to continue.");
  if (confirmation === "RESET") void invoke("run_recovery_action", { action: "safe-reset", confirmation });
});
