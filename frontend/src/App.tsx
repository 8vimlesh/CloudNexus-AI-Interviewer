import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { NavLink, Outlet, Navigate, Link, useNavigate } from "react-router-dom";
import {
  Cloud,
  LayoutDashboard,
  Users,
  CalendarDays,
  LogOut,
  ArrowRight,
  Plus,
  AudioLines,
} from "lucide-react";
import {
  api,
  save,
  leave,
  cache,
  useData,
  label,
  type Slot,
  type Application,
  type Job,
  type Person,
} from "./api";

export function Brand() {
  return (
    <strong className="brand">
      <Cloud size={28} /> Cloud Nexus
    </strong>
  );
}
const login = z.object({ email: z.email(), password: z.string().min(1) });
export function Login() {
  const {
    register,
    handleSubmit,
    formState: { isSubmitting, errors },
  } = useForm({ resolver: zodResolver(login) });
  const [error, set] = useState("");
  const nav = useNavigate();
  return (
    <div className="login">
      <aside>
        <Brand />
        <div>
          <AudioLines size={64} />
          <h1>
            Every interview,
            <br />
            in one place.
          </h1>
          <p>From the first invitation to the final review.</p>
        </div>
        <small>Cloud Nexus • Hiring workspace</small>
      </aside>
      <main>
        <form
          onSubmit={handleSubmit(async (data) => {
            try {
              save(await api("/auth/login", data));
              nav("/", { replace: true });
            } catch (e) {
              set((e as Error).message);
            }
          })}
        >
          <small>HR WORKSPACE</small>
          <h1>Welcome back</h1>
          <p>Sign in to manage your interviews.</p>
          <label>
            Work email
            <input
              type="email"
              autoComplete="username"
              placeholder="name@company.com"
              {...register("email")}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete="current-password"
              {...register("password")}
            />
          </label>
          <em>{errors.email?.message || errors.password?.message || error}</em>
          <button disabled={isSubmitting}>
            Sign in <ArrowRight size={18} />
          </button>
        </form>
      </main>
    </div>
  );
}
export function Layout() {
  const me = useData<Person>(sessionStorage.access ? "/auth/me" : "");
  if (!sessionStorage.access) return <Navigate to="/login" />;
  return (
    <div className="shell">
      <aside>
        <Brand />
        <small>WORKSPACE</small>
        {(
          [
            ["/", "Dashboard", LayoutDashboard],
            ["/candidates", "Candidates", Users],
            ["/interviews", "Interviews", CalendarDays],
          ] as const
        ).map(([path, name, Icon]) => (
          <NavLink key={path} to={path}>
            <Icon size={19} />
            {name}
          </NavLink>
        ))}
        <footer>
          {me.data?.full_name}
          <button
            onClick={async () => {
              try {
                await api("/auth/logout", {});
              } finally {
                leave();
              }
            }}
          >
            <LogOut size={16} /> Sign out
          </button>
        </footer>
      </aside>
      <main>{me.error?.message || <Outlet />}</main>
    </div>
  );
}
export function DashboardPage() {
  const stats = useData<Record<string, number>>("/dashboard/stats");
  return (
    <>
      <small>HIRING OVERVIEW</small>
      <h1>Dashboard</h1>
      {stats.error?.message}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {Object.entries(stats.data || {}).map(([k, v]) => (
          <article key={k}>
            <p className="capitalize">{label(k)}</p>
            <b className="text-3xl">{v}</b>
          </article>
        ))}
      </div>
      <Interviews upcoming />
    </>
  );
}
function CandidateName({ id }: { id: string }) {
  const c = useData<Person>("/candidates/" + id);
  return <Link to={"/candidates/" + id}>{c.data?.full_name}</Link>;
}
export function Interviews({ upcoming = false }: { upcoming?: boolean }) {
  const slots = useData<Slot[]>("/interviews"),
    apps = useData<Application[]>("/applications"),
    jobs = useData<Job[]>("/jobs");
  const [open, setOpen] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState(""), [invite, setInvite] = useState("");
  const rows = slots.data?.filter(
    (s) =>
      !upcoming ||
      (s.interview_status === "scheduled" &&
        Date.parse(s.scheduled_at) >= slots.dataUpdatedAt),
  );
  return (
    <>
      <header><h2>{upcoming ? "Upcoming interviews" : "Interviews"}</h2>{!upcoming && <button onClick={() => { setOpen(true); setError(""); }}><Plus /> Schedule Interview</button>}</header>
      {invite && <p role="status">Interview scheduled. <a href={invite}>{invite}</a> <button className="light" onClick={() => navigator.clipboard.writeText(invite)}>Copy link</button></p>}
      {open && <div className="overlay"><form role="dialog" aria-label="Schedule interview" onSubmit={async (e) => {
        e.preventDefault(); setBusy(true); setError("");
        try {
          const data = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
          const found = await api<{ items: Person[] }>("/candidates?page=1&search=" + encodeURIComponent(data.email));
          const candidate = found.items.find((p) => p.email.toLowerCase() === data.email.toLowerCase()) || await api<Person>("/candidates", { full_name: data.name, email: data.email });
          let resumeId: string | undefined;
          const file = (e.currentTarget.elements.namedItem("resume") as HTMLInputElement).files?.[0];
          if (file) { const body = new FormData(); body.append("file", file); body.append("candidate_id", candidate.id); const resume = await api<{ id: string }>("/resumes/upload", body); resumeId = resume.id; }
          const roleId = jobs.data?.[0]?.id; if (!roleId) throw new Error("Create a default role before scheduling an interview.");
          const app = (await api<Application[]>("/applications")).find((a) => a.candidate_id === candidate.id && a.job_role_id === roleId) || await api<Application>("/applications", { candidate_id: candidate.id, job_role_id: roleId, resume_id: resumeId });
          const scheduled = new Date(data.time).toISOString();
          await api("/interviews/schedule", { application_id: app.id, candidate_id: candidate.id, scheduled_at: scheduled, duration_minutes: Number(data.duration || 45), interview_type: data.title || "General", difficulty_level: "intermediate" });
          const interviews = await api<Slot[]>("/interviews", undefined, "GET"); const created = interviews.find((s) => s.application_id === app.id && s.scheduled_at === scheduled) || interviews.filter((s) => s.application_id === app.id).at(-1);
          if (created) { const link = await api<{ candidate_url: string }>("/interviews/" + created.id + "/invitation"); setInvite(link.candidate_url); }
          setOpen(false); cache.invalidateQueries();
        } catch (x) { setError((x as Error).message); } finally { setBusy(false); }
      }}><h2>Schedule Interview</h2><label>Candidate Name<input name="name" required /></label><label>Candidate Email<input name="email" type="email" required /></label><label>Role / Interview Title<input name="title" placeholder="General" /></label><label>Date & Time<input name="time" type="datetime-local" required /></label><label>Duration<input name="duration" type="number" defaultValue="45" min="1" required /></label><label>Resume (optional)<input name="resume" type="file" accept=".pdf,.docx" /></label><em>{error}</em><button disabled={busy}>{busy ? "Scheduling…" : "Schedule Interview"}</button><button type="button" className="light" onClick={() => setOpen(false)}>Cancel</button></form></div>}
      <article className="overflow-x-auto">
        {slots.error?.message || apps.error?.message || jobs.error?.message}
        <table>
          <thead>
            <tr>
              <th>Candidate</th>
              <th>Job opening</th>
              <th>Local date & time</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {rows?.map((s) => {
              const a = apps.data?.find((a) => a.id === s.application_id);
              return (
                <tr key={s.id}>
                  <td>{a && <CandidateName id={a.candidate_id} />}</td>
                  <td>
                    {jobs.data?.find((j) => j.id === a?.job_role_id)?.title}
                  </td>
                  <td>{new Date(s.scheduled_at).toLocaleString()}</td>
                  <td>
                    {s.interview_status === "completed" ? (
                      <Link to={"/feedback/" + s.id}>View report →</Link>
                    ) : (
                      <span>{label(s.interview_status)}</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {!rows?.length && (
          <p>{slots.isLoading ? "Loading…" : "No interviews to display."}</p>
        )}
      </article>
    </>
  );
}
const defaults = {
  technical: 30,
  problem_solving: 25,
  practical: 20,
  project: 15,
  communication: 10,
};
export function JobsPage() {
  const jobs = useData<Job[]>("/jobs"),
    [edit, set] = useState<Job | null>(),
    [weights, update] = useState<Record<string, number>>(defaults),
    [error, fail] = useState("");
  const total = Object.values(weights).reduce((a, b) => a + b, 0);
  return (
    <>
      <header>
        <h1>Job openings</h1>
        <button
          onClick={() => {
            set(null);
            update(defaults);
          }}
        >
          <Plus />
          New job
        </button>
      </header>
      {jobs.error?.message}
      {edit !== undefined && (
        <form
          key={edit?.id}
          onSubmit={async (e) => {
            e.preventDefault();
            const d = Object.fromEntries(new FormData(e.currentTarget));
            const skills = (k: string) =>
              String(d[k])
                .split(",")
                .map((s) => s.trim())
                .filter(Boolean);
            try {
              await api(
                "/jobs" + (edit ? "/" + edit.id : ""),
                {
                  ...d,
                  required_skills: skills("required_skills"),
                  preferred_skills: skills("preferred_skills"),
                  assessment_weights: Object.fromEntries(
                    Object.entries(weights).map(([k, v]) => [k, v / 100]),
                  ),
                },
                edit ? "PUT" : "POST",
              );
              set(undefined);
              cache.invalidateQueries();
            } catch (x) {
              fail((x as Error).message);
            }
          }}
        >
          <label>
            Title
            <input required name="title" defaultValue={edit?.title} />
          </label>
          <label>
            Description
            <textarea
              required
              name="description"
              defaultValue={edit?.description}
            />
          </label>
          {(["required_skills", "preferred_skills"] as const).map((k) => (
            <label key={k}>
              {label(k)} (comma separated)
              <input name={k} defaultValue={edit?.[k].join(", ")} />
            </label>
          ))}
          <h3>Competency weights · {total}% / 100%</h3>
          {Object.entries(weights).map(([k, v]) => (
            <label key={k}>
              {label(k)} · {v}%
              <input
                type="range"
                value={v}
                onChange={(e) => update({ ...weights, [k]: +e.target.value })}
              />
            </label>
          ))}
          <em>{total !== 100 ? "Weights must total 100%" : error}</em>
          <button disabled={total !== 100}>Save job</button>
          <button
            className="light"
            type="button"
            onClick={() => set(undefined)}
          >
            Cancel
          </button>
        </form>
      )}
      {jobs.data?.map((j) => (
        <article key={j.id}>
          <header>
            <h3>{j.title}</h3>
            <button
              className="light"
              onClick={() => {
                set(j);
                update(
                  Object.fromEntries(
                    Object.entries(j.assessment_weights).map(([k, v]) => [
                      k,
                      Math.round(v * 100),
                    ]),
                  ),
                );
                window.scrollTo(0, 0);
              }}
            >
              Edit
            </button>
          </header>
          <p>{j.description}</p>
          {j.required_skills.map((s) => (
            <span key={s}>{s}</span>
          ))}
        </article>
      ))}
    </>
  );
}
