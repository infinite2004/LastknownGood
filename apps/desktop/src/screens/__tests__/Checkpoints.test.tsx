import {QueryClient,QueryClientProvider} from "@tanstack/react-query";
import {render,screen,waitFor} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {MemoryRouter,Routes,Route,Link} from "react-router-dom";
import {afterEach,expect,it,vi} from "vitest";
import {Checkpoints} from "../Checkpoints";

afterEach(()=>{vi.unstubAllGlobals();vi.restoreAllMocks();});
const sha="a".repeat(64);
const cp=(id:number, project_id:number)=>({id,project_id,name:`Checkpoint ${id}`,description:null,status:"known_good",created_at:"2026-12-27T00:00:00Z",firmware_hash:null,git_commit:null,immutable:true,snapshot:null,manifest:null,archive_file_sha256:sha,verification_status:"passed"});
function mount(acceptedButHidden=false){
  const requests:Array<{path:string;method:string;body:unknown}>=[];
  const json=(value:unknown,status=200)=>new Response(JSON.stringify(value),{status,headers:{"Content-Type":"application/json"}});
  vi.stubGlobal("fetch",vi.fn(async (raw:string,options?:RequestInit)=>{
    await Promise.resolve();
    const path=new URL(raw,"http://localhost").pathname.replace("/api/v1", "");
    const query=new URL(raw,"http://localhost").search;
    const method=options?.method??"GET";
    const body=typeof options?.body === "string" ? JSON.parse(options.body) : null;
    requests.push({path:path+query,method,body});
    if(path==="/projects/1/checkpoints") return json([cp(1,1),cp(2,1),cp(3,1)]);
    if(path==="/projects/2/checkpoints") return json([cp(4,2)]);
    if(path==="/projects/1/jobs") return json([{id:10,project_id:1,kind:"report_export",status:"completed",progress:100,attempts:1,max_attempts:3,result:{report_ids:[13,14]}}]);
    if(path==="/projects/2/jobs") return json([]);
    if(path==="/reports/13") return json({id:13,project_id:1,format:"json",checksum:sha});
    if(path==="/reports/14") return json({id:14,project_id:2,format:"markdown",checksum:sha});
    if(path==="/reports/13/download") return new Response(new Blob(["fixture"]));
    if(path==="/checkpoints/compare") return json({left:cp(body.left_checkpoint_id,1),right:cp(body.right_checkpoint_id,1),differences:{identical:true}});
    if(path==="/checkpoints/1/restore-preview") return json({checkpoint_id:1,destination:"/canonical/restore",archive_file_sha256:sha,archive_integrity:"passed",physical_functionality:"not_verified",restoration_completeness:"complete",writes_performed:false,files:[{relative_path:"firmware/main.ino"}],exclusions:[]});
    if(path==="/checkpoints/1/restore-extract") return json({checkpoint_id:1,destination:"/canonical/restore",verification:"passed",files_extracted:1});
    if(path==="/projects/1/report-jobs") return acceptedButHidden ? json({id:99,project_id:1,kind:"report_export",status:"queued"},202) : json({detail:"Response uncertain"},503);
    throw new Error(`Unexpected ${path}`);
  }));
  vi.spyOn(HTMLAnchorElement.prototype,"click").mockImplementation(()=>{});
  vi.stubGlobal("URL",Object.assign(URL,{createObjectURL:vi.fn(()=>"blob:fixture"),revokeObjectURL:vi.fn()}));
  render(<QueryClientProvider client={new QueryClient({defaultOptions:{queries:{retry:false}}})}><MemoryRouter initialEntries={["/projects/1/checkpoints"]}><Link to="/projects/2/checkpoints">Switch project</Link><Routes><Route path="/projects/:projectId/checkpoints" element={<Checkpoints/>}/></Routes></MemoryRouter></QueryClientProvider>);
  return requests;
}
it("hides comparison after changing selection and remounts project scope",async()=>{
  mount();const user=userEvent.setup();
  await user.click(await screen.findByLabelText("Select Checkpoint 1 for comparison"));
  await user.click(screen.getByLabelText("Select Checkpoint 2 for comparison"));
  await user.click(screen.getByRole("button",{name:"Compare selected"}));
  expect(await screen.findByText(/These two checkpoints are identical/)).toBeVisible();
  await user.click(screen.getByLabelText("Select Checkpoint 3 for comparison"));
  expect(screen.queryByText(/These two checkpoints are identical/)).not.toBeInTheDocument();
  await user.click(screen.getByText("Switch project"));
  expect(await screen.findByLabelText("Select Checkpoint 4 for comparison")).not.toBeChecked();
  expect(screen.queryByText(/Report job #10/)).not.toBeInTheDocument();
});
it("binds approval to the canonical preview destination, discards on edit",async()=>{
  const requests=mount(),user=userEvent.setup();
  await user.click((await screen.findAllByText("Preview and extract checkpoint"))[0]);
  const field=screen.getAllByLabelText("New or empty destination folder")[0];
  await user.type(field,"~/restore");
  await user.click(screen.getAllByRole("button",{name:"Preview without writing files"})[0]);
  expect(await screen.findByText("/canonical/restore")).toBeVisible();
  await user.type(field,"-changed");
  expect(screen.queryByRole("button",{name:"Approve extraction into this folder"})).not.toBeInTheDocument();
  await user.click(screen.getAllByRole("button",{name:"Preview without writing files"})[0]);
  await user.click(await screen.findByRole("button",{name:"Approve extraction into this folder"}));
  expect(await screen.findByText(/Verified 1 file\(s\) extracted/)).toBeVisible();
  expect(requests.filter(r=>r.path.endsWith("/restore-extract"))).toEqual([{path:"/checkpoints/1/restore-extract",method:"POST",body:{destination:"/canonical/restore",approved:true,archive_file_sha256:sha}}]);
});
it("recovers existing report jobs, checks report identity and blocks repeat on uncertain queue response",async()=>{
  const requests=mount(),user=userEvent.setup();
  await user.click(await screen.findByRole("button",{name:"Download json report #13"}));
  expect(await screen.findByText("Verified report handed to the download system.")).toBeVisible();
  expect(await screen.findByText(/Report #14 unavailable or unverified/)).toBeVisible();
  expect(requests.some(r=>r.path===`/reports/13/download?expected_project_id=1&expected_sha256=${sha}`)).toBe(true);
  expect(requests.some(r=>r.path.includes("/reports/14/download"))).toBe(false);
  await user.click(screen.getByRole("button",{name:"Export report"}));
  expect(await screen.findByText(/The export request may have been accepted/)).toBeVisible();
  expect(screen.getByRole("button",{name:"Export report"})).toBeDisabled();
  await user.click(screen.getByRole("button",{name:"Refresh report jobs"}));
  await waitFor(()=>expect(screen.getByRole("button",{name:"Export report"})).toBeEnabled());
  expect(requests.filter(r=>r.path.endsWith("/report-jobs"))).toHaveLength(1);
});

it("does not re-enable export merely because a successful refresh omitted the accepted job",async()=>{
  const requests=mount(true),user=userEvent.setup();
  await screen.findByText(/Report job #10/);
  await user.click(screen.getByRole("button",{name:"Export report"}));
  expect(await screen.findByText(/The export request may have been accepted/)).toBeVisible();
  await user.click(screen.getByRole("button",{name:"Refresh report jobs"}));
  await waitFor(()=>expect(screen.getByRole("button",{name:"Refresh report jobs"})).toBeEnabled());
  expect(screen.getByRole("button",{name:"Export report"})).toBeDisabled();
  expect(requests.filter(r=>r.path.endsWith("/report-jobs"))).toHaveLength(1);
});
