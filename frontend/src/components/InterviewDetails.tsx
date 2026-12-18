import { useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { CalendarDays, Clock3, Copy, Mail, X } from "lucide-react";
import { api, cache, label, useData, type Application, type Job, type Person, type Slot } from "../lib/api";
import "../styles/interview-details.css";

type Invitation = { candidate_url: string | null; link_status: "used" | "unused"; used_at: string | null; status: string };
type Feedback = { report: { overall_score: number | null; summary: string }; transcript: { question: string; answer: string | null }[] };

export default function InterviewDetails({ id, onClose, onUpdated }: { id: string; onClose: () => void; onUpdated: () => void }) {
  const interview = useData<Slot>(`/interviews/${id}`);
  const invitation = useData<Invitation>(`/interviews/${id}/invitation`);
  const app = useData<Application>(interview.data ? `/applications/${interview.data.application_id}` : "");
  const person = useData<Person>(app.data ? `/candidates/${app.data.candidate_id}` : "");
  const role = useData<Job>(app.data ? `/jobs/${app.data.job_role_id}` : "");
  const feedback = useData<Feedback>(interview.data?.interview_status === "completed" ? `/interviews/${id}/feedback` : "");
  const [editing, setEditing] = useState(false);
  const [newTime, setNewTime] = useState("");
  const [busy, setBusy] = useState(false);
  const [issue, setIssue] = useState("");
  const [copied, setCopied] = useState(false);
  const date = (value?: string) => value ? new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—";
  const status = interview.data?.interview_status || "scheduled";
  const expired = status === "scheduled" && !!interview.data && new Date(interview.data.token_expiry).getTime() <= Date.now();

  async function reschedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIssue("");
    if (!newTime || new Date(newTime).getTime() <= Date.now()) { setIssue("Choose a future date and time."); return; }
    setBusy(true);
    try {
      await api(`/interviews/${id}/reschedule`, { scheduled_at: new Date(newTime).toISOString(), timezone: Intl.DateTimeFormat().resolvedOptions().timeZone }, "PATCH");
      await Promise.all([interview.refetch(), invitation.refetch()]);
      cache.invalidateQueries();
      onUpdated();
      setEditing(false);
      setNewTime("");
    } catch (error) { setIssue((error as Error).message); }
    finally { setBusy(false); }
  }

  return <div className="interview-detail-overlay" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section className="interview-detail-panel" role="dialog" aria-modal="true" aria-label="Candidate interview details" onKeyDown={event => { if (event.key === "Escape") onClose(); }}>
      <header><div><small>INTERVIEW DETAILS</small><h2>{person.data?.full_name || "Candidate details"}</h2><p><Mail size={15} /> {person.data?.email || "Loading candidate…"}</p></div><button className="detail-close" type="button" onClick={onClose} aria-label="Close details"><X size={20} /></button></header>
      {interview.error ? <p role="alert">{interview.error.message}</p> : !interview.data ? <p>Loading interview…</p> : <>
        <div className="detail-overview"><div><span>Role</span><strong>{role.data?.title || "Loading…"}</strong></div><div><span>Duration</span><strong>{interview.data.duration_minutes} minutes</strong></div><div><span>Status</span><strong className={`detail-status status-${status}`}>{expired ? "Expired" : label(status)}</strong></div></div>
        <div className="detail-time"><p><CalendarDays size={17} /><span>Scheduled</span><strong>{date(interview.data.scheduled_at)}</strong></p><p><Clock3 size={17} /><span>Link expires</span><strong>{date(interview.data.token_expiry)}</strong></p></div>
        <div className="detail-link"><div><strong>Unique interview link</strong><span>{invitation.data?.used_at ? `Used on ${date(invitation.data.used_at)}` : expired || ["completed", "cancelled", "expired"].includes(status) ? "No longer active" : "Unused"}</span></div>{invitation.data?.candidate_url ? <div className="detail-link-row"><input readOnly value={invitation.data.candidate_url} aria-label="Candidate interview link" /><button type="button" onClick={async () => { await navigator.clipboard.writeText(invitation.data!.candidate_url!); setCopied(true); }}><Copy size={15} /> {copied ? "Copied" : "Copy link"}</button></div> : <p>Link unavailable.</p>}</div>
        {status === "scheduled" && !expired && <div className="detail-reschedule"><button className="detail-outline" type="button" onClick={() => setEditing(value => !value)}>Reschedule Interview</button>{editing && <form onSubmit={reschedule}><label htmlFor="hr-reschedule-time">New date & time</label><input id="hr-reschedule-time" type="datetime-local" required value={newTime} onChange={event => setNewTime(event.target.value)} /><p>This sends the candidate a new email and replaces the old invite link.</p>{issue && <em role="alert">{issue}</em>}<button disabled={busy}>{busy ? "Rescheduling…" : "Confirm new time"}</button></form>}</div>}
        <div className="detail-assessment"><h3>Evaluation & transcript</h3>{status === "completed" ? feedback.data ? <><p className="detail-score">Overall score <strong>{feedback.data.report.overall_score ?? "Unscored"}</strong></p><p>{feedback.data.report.summary}</p><h4>Transcript</h4>{feedback.data.transcript.map((entry, index) => <div className="detail-transcript" key={index}><strong>{entry.question}</strong><p>{entry.answer || "No answer recorded"}</p></div>)}<Link to={`/feedback/${id}`} onClick={onClose}>Open full report →</Link></> : <p>{feedback.error?.message || "Loading evaluation…"}</p> : <p>Evaluation and transcript will appear after the interview is complete.</p>}</div>
      </>}
    </section>
  </div>;
}
