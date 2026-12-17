import { useEffect, useRef, useState } from "react";
import { Mic, Volume2 } from "lucide-react";
import { cache } from "./api";
import { API_BASE } from "./api";
import { VoiceWaveform } from "./components/VoiceWaveform";

type Props = {
  questionId: string;
  question: string;
  path: string;
  disabled: boolean;
  append: (text: string) => void;
  reset: () => void;
  pending: (busy: boolean) => void;
};
type BrowserRecognition = { continuous: boolean; interimResults: boolean; lang: string; start(): void; stop(): void; onresult: (event: { results: ArrayLike<{ 0: { transcript: string }; isFinal: boolean }> }) => void; onend: () => void; onerror: (event: { error?: string }) => void };
export function Voice({ questionId, question, path, disabled, append, reset, pending }: Props) {
  const [status, setStatus] = useState("Connecting"),
    [hint, notify] = useState(""),
    [recording, record] = useState(false),
    [activeStream, setActiveStream] = useState<MediaStream | null>(null),
    [browserSpeech, setBrowserSpeech] = useState(true),
    [waiting, wait] = useState(false);
  const socket = useRef<WebSocket | null>(null),
    mic = useRef<MediaRecorder | null>(null),
    recognition = useRef<BrowserRecognition | null>(null),
    recordingState = useRef(false),
    player = useRef<HTMLAudioElement | null>(null);
  const handlers = useRef({ append, pending });
  useEffect(() => {
    handlers.current = { append, pending };
  }, [append, pending]);
  useEffect(() => {
    let closed = false,
      retry = 0,
      timer: number;
    const url = new URL(API_BASE || location.origin, location.href);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    url.pathname = path.replace("/public/", "/ws/").replace(/\/$/, "");
    function connect() {
      const ws = new WebSocket(url);
      socket.current = ws;
      ws.onmessage = (e) => {
        if (closed) return;
        const msg = JSON.parse(e.data);
        if (msg.state) cache.setQueryData([path + "details"], msg.state);
        if (msg.type === "interview.connected") {
          setStatus("Live");
          retry = 0;
          if (msg.stt === "browser") { setBrowserSpeech(true); notify("Browser speech recognition will transcribe your answer."); }
        }
        if (msg.question_id && msg.question_id !== questionId) return;
        if (msg.type === "candidate.transcript.partial") {
          handlers.current.append(msg.text);
          notify(
            msg.text
              ? "Review your transcript before submitting."
              : "No speech detected.",
          );
        } else if (msg.type === "interviewer.audio") {
          if (msg.audio) {
            player.current?.pause();
            const audio = new Audio("data:audio/mpeg;base64," + msg.audio);
            player.current = audio;
            audio.play().catch(() => notify("Playback unavailable."));
          } else if (window.speechSynthesis) {
            speechSynthesis.cancel();
            speechSynthesis.speak(new SpeechSynthesisUtterance(msg.text));
          } else notify("This browser cannot read aloud.");
        } else if (msg.type === "interview.error") notify(msg.message);
        else return;
        wait(false);
        handlers.current.pending(false);
      };
      ws.onclose = (e) => {
        if (closed) return;
        setStatus("Offline · reconnecting");
        wait(false);
        handlers.current.pending(false);
        if (mic.current?.state === "recording") mic.current.stop();
        if (e.code !== 1008 && e.code !== 1000)
          timer = window.setTimeout(
            connect,
            Math.min(15000, 1000 * 2 ** retry++),
          );
      };
    }
    connect();
    return () => {
      closed = true;
      recordingState.current = false;
      clearTimeout(timer);
      const ws = socket.current;
      if (ws?.readyState === 1)
        ws.send(JSON.stringify({ type: "interview.disconnected" }));
      ws?.close();
      player.current?.pause();
      window.speechSynthesis?.cancel();
      if (mic.current) {
        mic.current.ondataavailable = null;
        mic.current.stream.getTracks().forEach((t) => t.stop());
      }
      recognition.current?.stop();
      handlers.current.pending(false);
    };
  }, [path, questionId]);
  useEffect(() => {
    if (!disabled && question) {
      window.speechSynthesis?.cancel();
      window.speechSynthesis?.speak(new SpeechSynthesisUtterance(question));
    }
  }, [question, disabled]);
  function browserSpeak() {
    player.current?.pause();
    if (!window.speechSynthesis) { notify("Speech unavailable. Read the question above."); return; }
    speechSynthesis.cancel();
    speechSynthesis.speak(new SpeechSynthesisUtterance(question));
  }
  function send(type: string, audio?: string) {
    if (socket.current?.readyState !== 1) {
      if (type === "interviewer.speak") { browserSpeak(); return; }
      notify("Connection lost. Please reconnect before recording.");
      pending(false);
      return;
    }
    wait(true);
    pending(true);
    notify("");
    socket.current.send(
      JSON.stringify({ type, question_id: questionId, audio }),
    );
  }
  async function toggle() {
    if (recognition.current) { recordingState.current = false; record(false); recognition.current.stop(); return; }
    if (mic.current?.state === "recording") {
      mic.current.stop();
      return;
    }
    let stream: MediaStream | undefined;
    if (browserSpeech) {
      try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); setActiveStream(stream); } catch { notify("Microphone permission was denied. Please allow microphone access."); return; }
      const Recognition = (window as unknown as { SpeechRecognition?: new () => BrowserRecognition; webkitSpeechRecognition?: new () => BrowserRecognition }).SpeechRecognition || (window as unknown as { webkitSpeechRecognition?: new () => BrowserRecognition }).webkitSpeechRecognition;
      if (!Recognition) { notify("Browser speech recognition is unavailable. Please try again."); return; }
      const rec = new Recognition(); recognition.current = rec; rec.continuous = true; rec.interimResults = true; rec.lang = "en-IN"; recordingState.current = true; record(true); pending(false); notify("Listening… speak your answer, then click Stop & transcribe.");
      rec.onresult = (event) => { for (let i = 0; i < event.results.length; i++) { const result = event.results[i]; if (result?.isFinal) handlers.current.append(result[0].transcript); } };
      rec.onerror = (event) => { const code = event.error || "unknown"; notify(code === "not-allowed" || code === "service-not-allowed" ? `Speech recognition blocked (${code}). Allow microphone and speech access.` : `Speech recognition error (${code}). You can keep speaking or click Stop.`); if (code === "not-allowed" || code === "service-not-allowed") { recordingState.current = false; record(false); stream?.getTracks().forEach((t) => t.stop()); setActiveStream(null); recognition.current = null; } };
      rec.onend = () => { if (recordingState.current) { try { rec.start(); } catch { /* already restarting */ } } else { recognition.current = null; stream?.getTracks().forEach((t) => t.stop()); setActiveStream(null); pending(false); } };
      rec.start(); return;
    }
    const connection = socket.current;
    try {
      player.current?.pause();
      window.speechSynthesis?.cancel();
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (connection?.readyState !== 1) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const type = ["audio/webm;codecs=opus", "audio/mp4"].find((t) =>
        MediaRecorder.isTypeSupported(t),
      );
      if (!type) throw new Error();
      const recorder = new MediaRecorder(stream, {
        mimeType: type,
        audioBitsPerSecond: 48000,
      });
      mic.current = recorder;
      setActiveStream(stream);
      recorder.ondataavailable = ({ data }) => {
        if (!data.size || data.size > 2097152) {
          notify("Try a shorter clip.");
          pending(false);
          return;
        }
        const reader = new FileReader();
        reader.onload = () => {
          if (connection === socket.current && connection.readyState === 1)
            send("candidate.audio", String(reader.result).split(",")[1]);
        };
        reader.readAsDataURL(data);
      };
      recorder.start();
      record(true);
      pending(true);
      notify("Recording up to 45 seconds. Stop to transcribe.");
      const timer = window.setTimeout(() => {
        if (recorder.state === "recording") recorder.stop();
      }, 45000);
      recorder.onstop = () => {
        clearTimeout(timer);
        record(false);
        recorder.stream.getTracks().forEach((t) => t.stop());
        setActiveStream(null);
      };
    } catch {
      stream?.getTracks().forEach((t) => t.stop());
      notify("Could not transcribe audio. Please click Re-record and speak clearly.");
    }
  }
  useEffect(() => {
    if (disabled) {
      recordingState.current = false;
      if (mic.current?.state === "recording") mic.current.stop();
      recognition.current?.stop();
    }
  }, [disabled]);
  return (
    <section>
      <VoiceWaveform stream={activeStream} active={recording} />
      <div className="flex flex-wrap gap-2">
        <button
          className="light"
          disabled={disabled || waiting || recording}
          onClick={() => send("interviewer.speak")}
        >
          <Volume2 />
          Read question
        </button>
        <button className="light" disabled={disabled || recording || waiting} onClick={() => { reset(); notify("Ready to record a new answer."); }}>Re-record</button>
        <button
          disabled={!recording && (disabled || waiting || status !== "Live")}
          onClick={toggle}
        >
          <Mic />
          {recording
            ? "Stop & transcribe"
            : waiting
              ? "Processing…"
              : "Record answer"}
        </button>
        <button className="light" onClick={() => {
          if (player.current) { if (player.current.paused) void player.current.play().catch(() => notify("Playback unavailable.")); else player.current.pause(); }
          else if (window.speechSynthesis) { if (speechSynthesis.paused) speechSynthesis.resume(); else speechSynthesis.pause(); }
        }}>Pause / resume</button>
        <button className="light" onClick={() => { player.current?.pause(); window.speechSynthesis?.cancel(); }}>Stop playback</button>
        <span>{status}</span>
      </div>
      <p role="status">
        {hint ||
          "Voice recording is transcribed in memory for HR review. Raw audio is discarded."}
      </p>
    </section>
  );
}
