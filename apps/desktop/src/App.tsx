import { Route, Routes } from "react-router-dom";
import { TopNav } from "./components/TopNav";
import { Toasts } from "./components/Toasts";
import { ProjectList } from "./screens/ProjectList";
import { NewProject } from "./screens/NewProject";
import { Workspace } from "./screens/Workspace";
import { Checkpoints } from "./screens/Checkpoints";
import { Settings } from "./screens/Settings";
import { SystemRecovery } from "./screens/SystemRecovery";
import { BoardContextSetup } from "./screens/BoardContextSetup";
import { ProjectSettings } from "./screens/ProjectSettings";
import { JobsRecovery } from "./screens/JobsRecovery";
import { EngineeringAssistant } from "./screens/EngineeringAssistant";
import { FrozenSnapshot } from "./screens/FrozenSnapshot";
import { CaptureInbox } from "./screens/CaptureInbox";
import { Help } from "./screens/Help";

export default function App() {
  return (
    <div className="shell">
      <TopNav />
      <div className="shell-main">
        <Routes>
          <Route path="/" element={<ProjectList />} />
          <Route path="/projects/new" element={<NewProject />} />
          <Route path="/projects/:projectId" element={<Workspace />} />
          <Route path="/projects/:projectId/checkpoints" element={<Checkpoints />} />
          <Route path="/projects/:projectId/jobs" element={<JobsRecovery />} />
          <Route path="/projects/:projectId/assistant" element={<EngineeringAssistant />} />
          <Route path="/projects/:projectId/assistant/conversations/:conversationId/context-versions/:versionId" element={<FrozenSnapshot />} />
          <Route path="/projects/:projectId/setup" element={<BoardContextSetup />} />
          <Route path="/projects/:projectId/settings" element={<ProjectSettings />} />
          <Route path="/capture-inbox" element={<CaptureInbox />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/recovery" element={<SystemRecovery />} />
          <Route path="/help" element={<Help />} />
        </Routes>
      </div>
      <Toasts />
    </div>
  );
}
