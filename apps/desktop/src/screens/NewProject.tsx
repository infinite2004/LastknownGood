import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { z } from "zod";
import { useBoards, useCreateProject } from "../api/hooks";
import { describeError } from "../components/common";
import { useUiStore } from "../stores/ui";

const schema = z.object({
  name: z.string().trim().min(1, "Give the project a name.").max(120, "Keep the name under 120 characters."),
  description: z.string().trim().max(2000).optional(),
  board_profile_id: z.string().optional(),
  firmware_path: z.string().trim().max(1024).optional(),
  git_repository_path: z.string().trim().max(1024).optional(),
  power_source: z.string().trim().max(200).optional(),
});

type FormValues = z.infer<typeof schema>;

export function NewProject() {
  const navigate = useNavigate();
  const { data: boards } = useBoards();
  const createProject = useCreateProject();
  const pushToast = useUiStore((s) => s.pushToast);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  const onSubmit = handleSubmit(async (values) => {
    try {
      const project = await createProject.mutateAsync({
        name: values.name,
        description: values.description || null,
        board_profile_id: values.board_profile_id ? Number(values.board_profile_id) : null,
        firmware_path: values.firmware_path || null,
        git_repository_path: values.git_repository_path || null,
        power_source: values.power_source || null,
      });
      pushToast("success", `Project "${project.name}" created.`);
      navigate(`/projects/${project.id}`);
    } catch (error) {
      pushToast("error", describeError(error));
    }
  });

  return (
    <main className="page">
      <div className="page-head">
        <h1>New project</h1>
      </div>
      <form className="form-grid" onSubmit={onSubmit} noValidate>
        <div className="field">
          <label htmlFor="np-name">Name</label>
          <input id="np-name" {...register("name")} placeholder="Greenhouse controller" autoFocus />
          {errors.name && <p className="field-error">{errors.name.message}</p>}
        </div>

        <div className="field">
          <label htmlFor="np-board">Board</label>
          <select id="np-board" {...register("board_profile_id")} defaultValue="">
            <option value="">Select later</option>
            {boards?.map((board) => (
              <option key={board.id} value={board.id}>
                {board.name}
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor="np-desc">Description</label>
          <textarea id="np-desc" rows={3} {...register("description")} placeholder="What is this device supposed to do?" />
        </div>

        <div className="field">
          <label htmlFor="np-fw">Firmware folder (optional)</label>
          <input id="np-fw" {...register("firmware_path")} placeholder="/path/to/sketch" className="mono" />
          <p className="small dim">LastKnownGood watches this folder for changes. It never edits or flashes anything.</p>
        </div>

        <div className="field">
          <label htmlFor="np-git">Git repository (optional)</label>
          <input id="np-git" {...register("git_repository_path")} placeholder="/path/to/repo" className="mono" />
        </div>

        <div className="field">
          <label htmlFor="np-power">Power source (optional)</label>
          <input id="np-power" {...register("power_source")} placeholder="USB 5V from laptop" />
        </div>

        <div className="row">
          <button type="submit" className="primary" disabled={isSubmitting}>
            {isSubmitting ? "Creating…" : "Create project"}
          </button>
          <button type="button" className="ghost" onClick={() => navigate(-1)}>
            Cancel
          </button>
        </div>
      </form>
    </main>
  );
}
