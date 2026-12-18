import { Voice } from "../components/Voice";
import { useState, useEffect } from "react";
import { useParams } from "react-router-dom";
import { AudioLines, Mic, Volume2, Wifi, CheckCircle } from "lucide-react";
import { api, apiUrl, useData, cache } from "../lib/api";
import { Brand } from "./App";
import "../styles/portal-studio.css";
type Session = {
  role: string;
  status: string;
  duration_minutes: number;
  question: string;
  question_id: string;
  answered: number;
  total: number;
  deadline: string;
  completed: boolean;
  audio_storage_enabled: boolean;
};
function Checks({ onReady }: { onReady: (ready: boolean) => void }) {
  const [mic, m] = useState("Check mic"),
    [audio, a] = useState("Play tone"),
    [network, n] = useState("Check network"),
    [micOk, setMicOk] = useState(false), [speakerOk, setSpeakerOk] = useState(false),
    [networkOk, setNetworkOk] = useState(false);
  useEffect(() => onReady(micOk && speakerOk && networkOk), [micOk, speakerOk, networkOk, onReady]);
  return (
    <div className="portal-checks">
      <button
        className="light"
        onClick={async () => {
          try {
            const stream = await navigator.mediaDevices.getUserMedia({
              audio: true,
            });
            const context = new AudioContext();
            const analyser = context.createAnalyser();
            const source = context.createMediaStreamSource(stream); source.connect(analyser);
            const values = new Uint8Array(analyser.frequencyBinCount); let frames = 0;
            const sample = () => {
              analyser.getByteTimeDomainData(values);
              m(`Microphone level ${Math.round(Math.max(...values.map((v) => Math.abs(v - 128))) / 128 * 100)}%`);
              if (++frames < 25) requestAnimationFrame(sample);
              else { setMicOk(true); m("Microphone ready"); stream.getTracks().forEach((t) => t.stop()); context.close(); }
            }; sample();
          } catch {
            m("Mic unavailable");
          }
        }}
      >
        <Mic />
        {mic}
      </button>
      <button
        className="light"
        onClick={() => {
          try {
            const ctx = new AudioContext(),
              tone = ctx.createOscillator(),
              gain = ctx.createGain();
            gain.gain.value = 0.08;
            tone.connect(gain).connect(ctx.destination);
            tone.start();
            tone.stop(ctx.currentTime + 0.4);
            tone.onended = () => ctx.close();
            a("Did you hear the tone?");
          } catch {
            a("Unavailable");
          }
        }}
      >
        <Volume2 />
        {audio}
      </button>
      {audio !== "Play tone" && <button className="light" onClick={() => { setSpeakerOk(true); a("Speaker confirmed"); }}>Yes, I heard it</button>}
      <button
        className="light"
        onClick={async () => {
          try {
            const started = performance.now();
            const token = location.pathname.split("/").pop();
            const r = await fetch(apiUrl("/public/interviews/" + token + "/details"), { cache: "no-store" });
            n(r.ok ? `Connected · ${Math.round(performance.now() - started)} ms` : "Check failed"); setNetworkOk(r.ok);
          } catch {
            n("Offline"); setNetworkOk(false);
          }
        }}
      >
        <Wifi />
        {network}
      </button>
    </div>
  );
}

function BrowserWarning() {
  const [unsupported, setUnsupported] = useState(false);
  useEffect(() => {
    const firefox = /Firefox\//i.test(navigator.userAgent);
    const brave = (navigator as Navigator & { brave?: { isBrave?: () => Promise<boolean> } }).brave;
    if (firefox) { setUnsupported(true); return; }
    void brave?.isBrave?.().then(setUnsupported).catch(() => undefined);
  }, []);
  if (!unsupported) return null;
  return <aside role="status" className="rounded border border-amber-300 bg-amber-50 p-3 text-amber-900">
    Voice transcription requires Google Chrome or Microsoft Edge. Please reopen this link in Chrome or Edge to complete your interview.
  </aside>;
}
function Active({
  session: s,
  submit,
  busy,
  issue,
}: {
  session: Session;
  submit: (step: string, data?: unknown) => void;
  busy: boolean;
  issue: string;
}) {
  const [answer, set] = useState(""),
    [seconds, tick] = useState(() =>
      Math.ceil((Date.parse(s.deadline) - Date.now()) / 1000),
    );
  const [voiceBusy, pending] = useState(false);
  const [isRecording, setRecording] = useState(false);
  const path = "/public/interviews/" + useParams().token + "/";
  const [preview, setPreview] = useState("");
  useEffect(() => {
    const timer = setInterval(
      () =>
        tick(
          Math.max(0, Math.ceil((Date.parse(s.deadline) - Date.now()) / 1000)),
        ),
      500,
    );
    return () => {
      clearInterval(timer);
    };
  }, [s.deadline]);
  useEffect(() => {
    if (seconds > 0 || busy) return;
    const timer = setTimeout(() => submit("complete"), 1000);
    return () => clearTimeout(timer);
  }, [seconds, busy, submit]);
  return (
    <div className="studio-active">
      <header className="studio-progress">
        <b>
          Question {s.answered + 1} of {s.total}
        </b>
        <span>
          {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}{" "}
          remaining
        </span>
      </header>
      <progress value={s.answered} max={s.total} />
      <div className="studio-columns"><article className="studio-stage ai"><div className={`studio-orb ${isRecording ? "is-listening" : ""}`}><span /><span /><span /><AudioLines /></div><small>AI INTERVIEWER</small><h2>{s.question}</h2></article><aside className="studio-transcript"><header><b>Live Voice Transcript</b><span className={isRecording ? "listening-dot" : ""}>{isRecording ? "Listening" : voiceBusy ? "Processing" : "Ready"}</span></header><div className="studio-transcript-text" aria-live="polite"><p>{[answer, preview].filter(Boolean).join(" ") || "Start speaking to see your transcript here."}</p></div>
      <Voice
        path={path}
        questionId={s.question_id}
        question={s.question}
        disabled={busy || seconds <= 0}
        append={(text) =>
          set((old) => (old + " " + text).trim().slice(0, 16000))
        }
        preview={setPreview}
        onRecording={setRecording}
        reset={() => { set(""); setPreview(""); }}
        pending={pending}
      />
      {seconds <= 0 ? (
        <p>Time is up. The interview has ended.</p>
      ) : (
        <>
        {issue && <p className="studio-submit-error" role="alert">{issue}</p>}
        <footer className="studio-actions">
          <button
            disabled={busy}
            className="light"
            onClick={() => {
              if (confirm("End this interview without submitting this answer?"))
                submit("complete");
            }}
          >
            End interview
          </button>
          <button
            disabled={busy || !(answer.trim() || preview.trim())}
            onClick={() =>
              submit("response", { question_id: s.question_id, answer: [answer, preview].filter(Boolean).join(" ").trim() })
            }
          >
            {busy ? "Saving…" : "Submit answer →"}
          </button>
        </footer>
        </>
      )}
      </aside></div>
    </div>
  );
}
export default function Portal() {
  const { token } = useParams();
  const path = "/public/interviews/" + token + "/",
    key = path + "details";
  const { data: s, error, refetch } = useData<Session>(key, true);
  const [agree, consent] = useState(false),
    [busy, wait] = useState(false),
    [issue, fail] = useState(""), [checksOk, setChecksOk] = useState(false);
  async function submit(step: string, data?: unknown) {
    wait(true);
    fail("");
    try {
      if (step === "start")
        await api(path + "consent", {
          ai_consent: true,
          recording_consent: true,
        });
      const updated = await api<Session>(path + step, data || {});
      cache.setQueryData([key], updated);
    } catch (e) {
      fail((e as Error).message);
      await refetch();
    } finally {
      wait(false);
    }
  }
  return (
    <div className="portal portal-studio">
      <header className="studio-topbar"><Brand /><span>{s?.role || "Candidate interview"} · {s?.duration_minutes || "—"} min</span><span>{s?.status === "in_progress" ? "● Live session" : "Device check"}</span></header>
      <main className={s?.status === "scheduled" ? "studio-lobby" : "studio-main"}>
        {!s ? (
          error?.message?.includes("no longer active") ? (
            <section className="studio-link-closed" role="alert">
              <span aria-hidden="true">✦</span>
              <small>INTERVIEW LINK CLOSED</small>
              <h1>Link Already Used / Expired</h1>
              <p>This interview link has already been used and is no longer active.</p>
              <p>If you believe this is a mistake, please contact HR.</p>
            </section>
          ) : <section className="studio-link-closed" role="status">
            <h2>{error?.message || "Checking invitation…"}</h2>
            <button onClick={() => refetch()}>Check again</button>
          </section>
        ) : s.completed ? (
          <>
            <CheckCircle size={50} />
            <h1>Interview complete</h1>
            <p>
              Thank you. Your responses have been saved for HR review. You can
              close this tab.
            </p>
          </>
        ) : s.status === "in_progress" ? (
          <Active key={s.question_id} session={s} submit={submit} busy={busy} issue={issue} />
        ) : (
          <div className="studio-lobby-grid"><section className="studio-intro">
            <small>CANDIDATE INTERVIEW</small>
            <h1>{s.role}</h1>
            <p>
              {s.duration_minutes} minutes · Ends at{" "}
              {new Date(s.deadline).toLocaleTimeString()}
            </p>
            <p>
              Find a quiet place. Answer every question by voice. Your spoken
              answer is transcribed for HR review; raw audio is discarded. Reopen
              this link to resume before time expires.
            </p>
            </section><section className="studio-device-panel"><h3>Device check</h3>
            <BrowserWarning />
            <p>
              A working microphone and speaker are required to start this voice interview.
            </p>
            <Checks onReady={setChecksOk} />
            <label className="portal-consent">
              <input
                type="checkbox"
                checked={agree}
                onChange={(e) => consent(e.target.checked)}
              />
              I consent to AI-generated questions and evaluation, and to
              collecting my spoken answers and their transcripts for HR review.
              {s.audio_storage_enabled
                ? " Voice clips may also be stored privately for HR review."
                : " Raw audio is not stored."}{" "}
              HR makes the final decision.
            </label>
            <button
              className="portal-start"
              disabled={!agree || !checksOk || busy}
              onClick={() => submit("start")}
            >
              {busy ? "Preparing questions…" : "Start Interview →"}
            </button></section></div>
        )}
        {s?.status !== "in_progress" && <em role="alert">{issue}</em>}
      </main>
    </div>
  );
}
