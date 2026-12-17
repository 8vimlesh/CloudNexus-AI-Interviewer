import { useParams } from "react-router-dom";
import { useState } from "react";
import { api, label, useData, cache } from "./api";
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
      <article>
        <h2>Overall · {r.overall_score ?? "Unscored"}</h2>
        <p>{r.summary}</p>
        {Object.entries(r.skill_assessment.scores).map(([k, v]) => (
          <section className="row" key={k}>
            {label(k)}
            <b>{v ?? "Unscored"}</b>
          </section>
        ))}
        <p>Strengths · {r.strengths.join(", ")}</p>
        <p>Weaknesses · {r.weaknesses.join(", ")}</p>
        <p>
          Further assessment ·{" "}
          {r.skill_assessment.areas_for_further_assessment.join(", ")}
        </p>
      </article>
      <h2>Transcript</h2>
      {data.transcript.map((t, i) => (
        <article key={i}>
          <h3>{t.question}</h3>
          <p>{t.answer || "No answer"}</p>
          <span>Score {t.score ?? "—"}</span>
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
