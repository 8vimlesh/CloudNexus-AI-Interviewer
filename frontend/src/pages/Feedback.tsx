import { useParams } from "react-router-dom";
import { useState } from "react";
import { api, label, useData, cache } from "../lib/api";
import "../styles/feedback.css";
type Data = {
  candidate: string;
  role: string;
  final_status: string;
  report: {
    overall_score: number | null;
    summary: string;
    strengths: string[];
    weaknesses: string[];
    skill_assessment: {
      scores: Record<string, number | null>;
      score_status?: Record<string, string>;
      coverage?: number;
      areas_for_further_assessment: string[];
    };
    recommendation: string;
    hr_comments: string;
  };
  transcript: {
    question: string;
    answer: string;
    score: number | null;
    confidence: number | null;
    evidence?: { quotes: string[]; reasoning: string };
  }[];
};
const categoryNames = new Set(["project", "practical", "technical", "communication", "problem_solving"]);
function notes(items: string[] | undefined, assessment = false) {
  return (items || []).flatMap(item => {
    const clean = String(item).replace(/\.\s*,\s*/g, ". ").trim().replace(/^[,.;\s]+|[,.;\s]+$/g, "");
    if (!clean) return [];
    const parts = clean.split(",").map(part => part.trim().toLowerCase().replaceAll(" ", "_"));
    if (parts.every(part => categoryNames.has(part)))
      return assessment ? parts.map(part => `Further assessment of ${label(part)} is recommended.`) : [];
    return [clean];
  }).filter((item, index, all) => all.indexOf(item) === index);
}
function NoteList({ title, items, assessment = false }: { title: string; items: string[] | undefined; assessment?: boolean }) {
  const clean = notes(items, assessment);
  return <section className="feedback-notes"><h3>{title}</h3>{clean.length ? <ul>{clean.map((item, index) => <li key={index}>{item}</li>)}</ul> : <p>None identified</p>}</section>;
}
const scoreText = (score: number | null | undefined) => score == null ? "Pending review" : `${Math.round(score)}%`;
export default function FeedbackReportPage() {
  const path = "/interviews/" + useParams().id + "/feedback";
  const { data, error } = useData<Data>(path);
  const [msg, set] = useState("");
  if (!data) return <p>{error?.message || "Loading report…"}</p>;
  const r = data.report;
  return (
    <>
      <header>
        <h1>{data.candidate}</h1>
        <button
          onClick={async () => {
            try {
              const url = URL.createObjectURL(
                await api<Blob>(path + "/export"),
              );
              const a = document.createElement("a");
              a.href = url;
              a.download = "Assessment.pdf";
              a.click();
              setTimeout(() => URL.revokeObjectURL(url), 30000);
            } catch (e) {
              set((e as Error).message);
            }
          }}
        >
          Download PDF
        </button>
      </header>
      <p>
        {data.role} · {label(data.final_status)}
      </p>
      <article className="feedback-card">
        <div className="feedback-overall"><div><small>OVERALL ASSESSMENT</small><h2>{scoreText(r.overall_score)}</h2></div><p>{r.summary}</p></div>
        <div className="feedback-scores">
          {Object.entries(r.skill_assessment?.scores || {}).map(([k, v]) => (
            <section className="feedback-score" key={k}>
              <div><span>{label(k)}</span><b>{scoreText(v)}</b></div>
              <progress value={v ?? 0} max={100} aria-label={`${label(k)} score`} />
              {r.skill_assessment.score_status?.[k] && r.skill_assessment.score_status[k] !== "verified" && <small>{r.skill_assessment.score_status[k] === "not_assessed" ? "No question evidence collected" : "Provisional · HR review advised"}</small>}
            </section>
          ))}
        </div>
        <div className="feedback-lists"><NoteList title="Strengths" items={r.strengths} /><NoteList title="Weaknesses" items={r.weaknesses} /><NoteList title="Further assessment" items={r.skill_assessment?.areas_for_further_assessment} assessment /></div>
      </article>
      <h2>Transcript</h2>
      {data.transcript.map((t, i) => (
        <article key={i}>
          <h3>{t.question}</h3>
          <p>{t.answer || "No answer"}</p>
          <span>Score {scoreText(t.score)}</span>
          <span>
            Confidence{" "}
            {t.confidence == null ? "—" : Math.round(t.confidence * 100) + "%"}
          </span>
          <p>{t.evidence?.reasoning}</p>
          {t.evidence?.quotes.map((q, j) => (
            <blockquote key={j}>“{q}”</blockquote>
          ))}
        </article>
      ))}
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          const d = Object.fromEntries(new FormData(e.currentTarget));
          try {
            await api(
              path + "/review",
              {
                ...d,
                overall_score:
                  d.overall_score === "" ? null : Number(d.overall_score),
              },
              "PUT",
            );
            set("Review saved");
            cache.invalidateQueries();
          } catch (x) {
            set((x as Error).message);
          }
        }}
      >
        <h2>HR review</h2>
        <label>
          Overall score
          <input
            type="number"
            min={0}
            max={100}
            step="any"
            name="overall_score"
            defaultValue={r.overall_score ?? ""}
          />
        </label>
        <label>
          Recommendation
          <textarea name="recommendation" defaultValue={r.recommendation} />
        </label>
        <label>
          Reason for override
          <input name="reason" />
        </label>
        <label>
          HR comments
          <textarea name="hr_comments" defaultValue={r.hr_comments} />
        </label>
        <label>
          Decision
          <select name="final_status" required defaultValue={data.final_status}>
            <option value="">Choose a decision</option>
            {[
              "selected",
              "rejected",
              "on_hold",
              "additional_interview_required",
            ].map((k) => (
              <option value={k} key={k}>
                {label(k)}
              </option>
            ))}
          </select>
        </label>
        <p role="status">{msg}</p>
        <button>Save decision</button>
      </form>
    </>
  );
}
