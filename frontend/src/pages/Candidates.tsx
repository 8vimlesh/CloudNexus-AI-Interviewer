import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  api,
  cache,
  label,
  useData,
  type Job,
  type Person,
  type Slot,
  type Application,
} from "../lib/api";
export function CandidatesPage() {
  const [search, find] = useState(""),
    [page, go] = useState(1),
    [error, fail] = useState("");
  const people = useData<{ items: Person[]; total: number }>(
    "/candidates?page=" + page + "&search=" + encodeURIComponent(search),
  );
  return (
    <>
      <h1>Candidates</h1>
      <details>
        <summary>Add candidate</summary>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const f = e.currentTarget;
            try {
              await api("/candidates", Object.fromEntries(new FormData(f)));
              f.reset();
              go(1);
              find("");
              fail("");
              cache.invalidateQueries();
            } catch (x) {
              fail((x as Error).message);
            }
          }}
        >
          <label>
            Full name
            <input name="full_name" required />
          </label>
          <label>
            Email
            <input type="email" name="email" required />
          </label>
          <em>{error}</em>
          <button>Add candidate</button>
        </form>
      </details>
      <input
        aria-label="Search candidates"
        placeholder="Search names, email or phone"
        value={search}
        onChange={(e) => {
          find(e.target.value);
          go(1);
        }}
      />
      <article>
        {people.error?.message}
        {people.data?.items.map((p) => (
          <Link key={p.id} className="row" to={"/candidates/" + p.id}>
            <b>{p.full_name}</b>
            <p>{p.email}</p>
          </Link>
        ))}
        <header>
          <button disabled={page === 1} onClick={() => go(page - 1)}>
            Previous
          </button>
          Page {page}
          <button
            disabled={page * 20 >= (people.data?.total || 0)}
            onClick={() => go(page + 1)}
          >
            Next
          </button>
        </header>
      </article>
    </>
  );
}
type Source = "explicit" | "inferred";
type Fact = { value: string; source: Source };
type PersonalInfo = {
  full_name: Fact | null;
  email: Fact | null;
  phone: Fact | null;
  location: Fact | null;
  links: Fact[];
};
type CandidateProfile = {
  personal_info: PersonalInfo;
  education: Fact[];
  employment_history: Fact[];
  languages: Fact[];
  frameworks: Fact[];
  databases: Fact[];
  cloud_tools: Fact[];
  projects: Fact[];
  certifications: Fact[];
};
type ResumeDetail = {
  id: string;
  updated_at: string;
  parsing_status: string;
  extracted_text: string | null;
  extracted_data: CandidateProfile | null;
  download_url: string;
  preview_url: string;
};
type FactListKey = Exclude<keyof CandidateProfile, "personal_info">;

function FactFields({
  title,
  facts,
  onChange,
}: {
  title: string;
  facts: Fact[];
  onChange: (facts: Fact[]) => void;
}) {
  return (
    <fieldset>
      <legend>{title}</legend>
      {facts.map((fact, index) => (
        <div className="flex flex-wrap gap-2 my-2" key={index}>
          <input
            aria-label={`${title} ${index + 1}`}
            value={fact.value}
            onChange={(e) =>
              onChange(
                facts.map((item, i) =>
                  i === index ? { ...item, value: e.target.value } : item,
                ),
              )
            }
          />
          <select
            aria-label={`${title} source ${index + 1}`}
            value={fact.source}
            onChange={(e) =>
              onChange(
                facts.map((item, i) =>
                  i === index
                    ? {
                        ...item,
                        source:
                          e.target.value === "inferred"
                            ? "inferred"
                            : "explicit",
                      }
                    : item,
                ),
              )
            }
          >
            <option value="explicit">Explicit</option>
            <option value="inferred">Inferred</option>
          </select>
          <small
            className={
              fact.source === "explicit"
                ? "rounded px-2 py-1 bg-emerald-100 text-emerald-800"
                : "rounded px-2 py-1 bg-amber-100 text-amber-800"
            }
          >
            {fact.source}
          </small>
          <button
            type="button"
            className="light"
            aria-label={`Remove ${title} ${index + 1}`}
            onClick={() => onChange(facts.filter((_, i) => i !== index))}
          >
            Remove
          </button>
        </div>
      ))}
      <button
        type="button"
        className="light"
        onClick={() => onChange([...facts, { value: "", source: "explicit" }])}
      >
        Add {title.toLowerCase()}
      </button>
    </fieldset>
  );
}

function Parsed({ id }: { id: string }) {
  const path = "/resumes/" + id;
  const resume = useData<ResumeDetail>(path, true);
  const [draft, setDraft] = useState<{
    updatedAt: string;
    profile: CandidateProfile;
  } | null>(null);
  const [saving, busy] = useState(false);
  const [error, fail] = useState("");
  const data =
    draft && resume.data && draft.updatedAt === resume.data.updated_at
      ? draft.profile
      : (resume.data?.extracted_data ?? null);

  function updateList(key: FactListKey, facts: Fact[]) {
    if (!data || !resume.data) return;
    setDraft({
      updatedAt: resume.data.updated_at,
      profile: { ...data, [key]: facts },
    });
  }
  function updatePersonal(key: keyof PersonalInfo, facts: Fact[]) {
    if (!data || !resume.data) return;
    const personalInfo =
      key === "links"
        ? { ...data.personal_info, links: facts }
        : { ...data.personal_info, [key]: facts[0] ?? null };
    setDraft({
      updatedAt: resume.data.updated_at,
      profile: { ...data, personal_info: personalInfo },
    });
  }
  async function saveCorrections() {
    if (!data) return;
    busy(true);
    fail("");
    const clean = (facts: Fact[]) =>
      facts.filter((fact) => fact.value.trim()).map((fact) => ({
        ...fact,
        value: fact.value.trim(),
      }));
    try {
      const personal = Object.fromEntries(
        (["full_name", "email", "phone", "location"] as const).map((key) => [
          key,
          data.personal_info[key]?.value.trim()
            ? {
                ...data.personal_info[key]!,
                value: data.personal_info[key]!.value.trim(),
              }
            : null,
        ]),
      );
      await api(
        path + "/extracted-data",
        {
          personal_info: {
            ...personal,
            links: clean(data.personal_info.links),
          },
          education: clean(data.education),
          employment_history: clean(data.employment_history),
          languages: clean(data.languages),
          frameworks: clean(data.frameworks),
          databases: clean(data.databases),
          cloud_tools: clean(data.cloud_tools),
          projects: clean(data.projects),
          certifications: clean(data.certifications),
        },
        "PATCH",
      );
      cache.invalidateQueries({ queryKey: [path] });
    } catch (x) {
      fail((x as Error).message);
    } finally {
      busy(false);
    }
  }

  return (
    <section>
      <header>
        <h3>Resume · {resume.data?.parsing_status || "Loading"}</h3>
        {resume.data?.download_url && (
          <a href={resume.data.download_url} target="_blank" rel="noreferrer">
            Download resume
          </a>
        )}
      </header>
      {resume.error?.message && <em role="alert">{resume.error.message}</em>}
      {resume.data?.download_url && (
        <iframe
          className="w-full h-[32rem] border rounded"
          src={resume.data.preview_url}
          title="Resume preview"
        />
      )}
      {resume.data?.parsing_status === "failed" && (
        <button
          className="light"
          disabled={saving}
          onClick={async () => {
            try {
              await api(path + "/analyze", {});
              await resume.refetch();
            } catch (x) {
              fail((x as Error).message);
            }
          }}
        >
          Retry extraction
        </button>
      )}
      {data && resume.data?.parsing_status === "completed" && (
        <>
          <p>Review and correct the extracted candidate profile.</p>
          <h4>Personal information</h4>
          {(
            [
              ["full_name", "Full name"],
              ["email", "Email"],
              ["phone", "Phone"],
              ["location", "Location"],
            ] as const
          ).map(([key, title]) => (
            <FactFields
              key={key}
              title={title}
              facts={data.personal_info[key] ? [data.personal_info[key]!] : []}
              onChange={(facts) => updatePersonal(key, facts)}
            />
          ))}
          <FactFields
            title="Links"
            facts={data.personal_info.links}
            onChange={(facts) => updatePersonal("links", facts)}
          />
          {(
            [
              "education",
              "employment_history",
              "languages",
              "frameworks",
              "databases",
              "cloud_tools",
              "projects",
              "certifications",
            ] as const
          ).map((key) => (
            <FactFields
              key={key}
              title={label(key)}
              facts={data[key]}
              onChange={(facts) => updateList(key, facts)}
            />
          ))}
          <button disabled={saving} onClick={saveCorrections}>
            {saving ? "Saving…" : "Save corrections"}
          </button>
        </>
      )}
      {error && <em role="alert">{error}</em>}
    </section>
  );
}
function zonedDateTime(value: string, timezone: string) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", {
      timeZone: timezone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    })
      .formatToParts(new Date(value))
      .map((part) => [part.type, part.value]),
  );
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

function Invitation({ interview }: { interview: Slot }) {
  const path = "/interviews/" + interview.id;
  const invitation = useData<{
    status: string;
    candidate_url: string | null;
  }>(path + "/invitation", true);
  const [editing, edit] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");

  async function cancel() {
    if (!confirm("Cancel this interview and invalidate its candidate link?"))
      return;
    setBusy(true);
    fail("");
    try {
      await api(path + "/cancel", undefined, "POST");
    } catch (x) {
      fail((x as Error).message);
    } finally {
      cache.invalidateQueries();
      setBusy(false);
    }
  }

  return (
    <div className="my-3 grid gap-2">
      <span>
        Invitation ·{" "}
        {invitation.error?.message || invitation.data?.status || "queued"}
      </span>
      {invitation.data?.candidate_url && (
        <div className="flex flex-wrap items-center gap-2">
          <a
            href={invitation.data.candidate_url}
            target="_blank"
            rel="noreferrer"
            className="break-all"
          >
            {invitation.data.candidate_url}
          </a>
          <button
            className="light"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(
                  invitation.data!.candidate_url!,
                );
                fail("Candidate link copied.");
              } catch {
                fail("Copy unavailable. Select the candidate link above.");
              }
            }}
          >
            Copy candidate link
          </button>
        </div>
      )}
      {interview.interview_status === "scheduled" && (
        <div className="flex flex-wrap gap-2">
          <button className="light" onClick={() => edit((open) => !open)}>
            {editing ? "Close reschedule" : "Reschedule"}
          </button>
          <button className="light" disabled={busy} onClick={cancel}>
            Cancel interview
          </button>
        </div>
      )}
      {editing && interview.interview_status === "scheduled" && (
        <form
          className="grid gap-2"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            fail("");
            try {
              const values = Object.fromEntries(
                new FormData(e.currentTarget),
              ) as Record<string, string>;
              const { Temporal } = await import("@js-temporal/polyfill");
              const scheduled_at = Temporal.PlainDateTime.from(values.time)
                .toZonedDateTime(values.timezone, { disambiguation: "reject" })
                .toInstant()
                .toString();
              await api(
                path + "/reschedule",
                {
                  scheduled_at,
                  timezone: values.timezone,
                  duration_minutes: Number(values.duration),
                },
                "PUT",
              );
              edit(false);
            } catch (x) {
              const message = (x as Error).message;
              fail(message);
              if (message.includes("Change saved but notification")) edit(false);
            } finally {
              cache.invalidateQueries();
              setBusy(false);
            }
          }}
        >
          <label>
            New date and time
            <input
              type="datetime-local"
              name="time"
              defaultValue={zonedDateTime(
                interview.scheduled_at,
                interview.timezone,
              )}
              required
            />
          </label>
          <label>
            Time zone
            <input
              name="timezone"
              defaultValue={interview.timezone}
              required
            />
          </label>
          <label>
            Duration in minutes
            <input
              name="duration"
              type="number"
              min={1}
              max={480}
              defaultValue={interview.duration_minutes}
              required
            />
          </label>
          <button disabled={busy}>
            {busy ? "Saving…" : "Save new time"}
          </button>
        </form>
      )}
      {error && <em role="status">{error}</em>}
    </div>
  );
}
export function CandidateDetailPage() {
  const { id } = useParams(),
    path = "/candidates/" + id;
  const person = useData<Person>(path),
    jobs = useData<Job[]>("/jobs"),
    apps = useData<Application[]>(path + "/applications"),
    resumes = useData<string[]>(path + "/resumes"),
    slots = useData<Slot[]>("/interviews");
  const [open, toggle] = useState(false),
    [error, fail] = useState(""),
    [busy, set] = useState(false),
    [statusBusy, setStatusBusy] = useState("");
  const [statusError, setStatusError] = useState("");
  const latest = resumes.data?.[0];
  async function updateApplicationStatus(applicationId: string, status: string) {
    setStatusBusy(applicationId);
    setStatusError("");
    try {
      await api(
        "/applications/" + applicationId + "/status",
        { status },
        "PATCH",
      );
      await apps.refetch();
    } catch (x) {
      setStatusError((x as Error).message);
    } finally {
      setStatusBusy("");
    }
  }
  return (
    <>
      <Link to="/candidates">← Candidates</Link>
      <header>
        <h1>{person.data?.full_name}</h1>
        <button
          onClick={() => {
            toggle(true);
            fail("");
          }}
        >
          Schedule interview
        </button>
      </header>
      <p>{person.error?.message || person.data?.email}</p>
      <article>
        <h3>Resume</h3>
        <label>
          Upload PDF or DOCX · 5 MB maximum
          <input
            disabled={busy}
            type="file"
            accept=".pdf,.docx"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              set(true);
              fail("");
              const body = new FormData();
              body.append("file", file);
              body.append("candidate_id", id!);
              try {
                await api("/resumes/upload", body);
              } catch (x) {
                fail((x as Error).message);
              } finally {
                set(false);
                resumes.refetch();
              }
            }}
          />
        </label>
        {latest && <Parsed id={latest} />}
      </article>
      <section>
        <h2>Applications</h2>
        {statusError && <em role="alert">{statusError}</em>}
        {apps.data?.map((application) => (
          <article key={application.id}>
            <header>
              <h3>
                {jobs.data?.find((job) => job.id === application.job_role_id)
                  ?.title || "Application"}
              </h3>
              <span>{label(application.status)}</span>
            </header>
            <label>
              Application status
              <select
                aria-label={`Application status for ${application.job_role_id}`}
                value={application.status}
                disabled={statusBusy === application.id}
                onChange={(e) =>
                  updateApplicationStatus(application.id, e.target.value)
                }
              >
                {[
                  "applied",
                  "under_review",
                  "shortlisted",
                  "interview_scheduled",
                  "interview_completed",
                  "selected",
                  "rejected",
                  "on_hold",
                  "additional_interview_required",
                  "withdrawn",
                ].map((status) => (
                  <option key={status} value={status}>
                    {label(status)}
                  </option>
                ))}
              </select>
            </label>
            {application.status !== "shortlisted" && (
              <button
                className="light"
                disabled={statusBusy === application.id}
                onClick={() =>
                  updateApplicationStatus(application.id, "shortlisted")
                }
              >
                Shortlist candidate
              </button>
            )}
          </article>
        ))}
        {!apps.data?.length && <p>No applications for this candidate yet.</p>}
      </section>
      {!open && <em>{error}</em>}
      <h2>Interview history</h2>
      {slots.data?.map((s) => {
        const a = apps.data?.find((a) => a.id === s.application_id);
        return (
          a && (
            <article key={s.id}>
              <h3>{jobs.data?.find((j) => j.id === a.job_role_id)?.title}</h3>
              <p>
                {new Date(s.scheduled_at).toLocaleString()} ·{" "}
                {label(s.interview_status)}
              </p>
              <Invitation interview={s} />
              {s.interview_status === "completed" && (
                <Link to={"/feedback/" + s.id}>View feedback</Link>
              )}
            </article>
          )
        );
      })}
      {open && (
        <div className="overlay">
          <form
            role="dialog"
            aria-label="Schedule interview"
            onSubmit={async (e) => {
              e.preventDefault();
              set(true);
              fail("");
              try {
                const d = Object.fromEntries(
                  new FormData(e.currentTarget),
                ) as Record<string, string>;
                const { Temporal } = await import("@js-temporal/polyfill");
                const scheduled_at = Temporal.PlainDateTime.from(d.time)
                  .toZonedDateTime(d.timezone, { disambiguation: "reject" })
                  .toInstant()
                  .toString();
                const roleId = d.job || jobs.data?.[0]?.id;
                if (!roleId) throw new Error("Create a role before scheduling an interview.");
                const app =
                  apps.data?.find((a) => a.job_role_id === roleId) ||
                  (await api<Application>("/applications", {
                    job_role_id: roleId,
                    candidate_id: id,
                    resume_id: latest,
                  }));
                await api("/interviews/schedule", {
                  application_id: app.id,
                  candidate_id: id,
                  scheduled_at,
                  timezone: d.timezone,
                  duration_minutes: +d.duration,
                  interview_type: d.type,
                  difficulty_level: d.level,
                });
                toggle(false);
              } catch (x) {
                fail((x as Error).message);
              } finally {
                cache.invalidateQueries();
                set(false);
              }
            }}
          >
            <h2>Schedule interview</h2>
            <label>
              Job
              <select name="job" required defaultValue="" disabled={jobs.isLoading}>
                <option value="" disabled>{jobs.isLoading ? "Loading roles…" : "Select a role"}</option>
                {jobs.data?.map((j) => (
                  <option key={j.id} value={j.id}>
                    {j.title}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Date and time
              <input type="datetime-local" required name="time" />
            </label>
            <label>
              Time zone
              <input
                list="zones"
                required
                name="timezone"
                defaultValue={Intl.DateTimeFormat().resolvedOptions().timeZone}
              />
              <datalist id="zones">
                {Intl.supportedValuesOf("timeZone").map((z) => (
                  <option key={z}>{z}</option>
                ))}
              </datalist>
            </label>
            <label>
              Minutes
              <input
                name="duration"
                type="number"
                min={1}
                max={480}
                defaultValue={45}
                required
              />
            </label>
            <label>
              Type
              <select name="type">
                <option>technical</option>
                <option>behavioral</option>
                <option>mixed</option>
              </select>
            </label>
            <label>
              Difficulty
              <select name="level">
                <option>medium</option>
                <option>easy</option>
                <option>hard</option>
              </select>
            </label>
            <em>{error}</em>
            <button disabled={busy || !apps.data || !resumes.data}>
              Schedule & invite
            </button>
            <button
              type="button"
              className="light"
              onClick={() => toggle(false)}
            >
              Cancel
            </button>
          </form>
        </div>
      )}
    </>
  );
}
