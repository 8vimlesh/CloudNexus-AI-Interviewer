import { useEffect, useRef, useState } from "react";
import { Mic, Volume2 } from "lucide-react";
import { cache, API_URL } from "../lib/api";
import { VoiceWaveform } from "./VoiceWaveform";

type Props = {
  questionId: string;
  question: string;
  path: string;
  disabled: boolean;
  append: (text: string) => void;
  preview: (text: string) => void;
  onRecording: (recording: boolean) => void;
  reset: () => void;
  pending: (busy: boolean) => void;
};
type BrowserRecognition = { continuous: boolean; interimResults: boolean; lang: string; start(): void; stop(): void; onresult: (event: { resultIndex: number; results: ArrayLike<{ 0: { transcript: string }; isFinal: boolean }> }) => void; onend: () => void; onerror: (event: { error?: string }) => void };
export function Voice({ questionId, question, path, disabled, append, preview, onRecording, reset, pending }: Props) {
  const [status, setStatus] = useState("Connecting"),
    [hint, notify] = useState(""),
    [recording, record] = useState(false),
    [paused, setPaused] = useState(false),
    [activeStream, setActiveStream] = useState<MediaStream | null>(null),
    [browserSpeech, setBrowserSpeech] = useState(true),
    [waiting, wait] = useState(false);
  const socket = useRef<WebSocket | null>(null),
    mic = useRef<MediaRecorder | null>(null),
    recognition = useRef<BrowserRecognition | null>(null),
    recordingState = useRef(false),
    pausedState = useRef(false),
    player = useRef<HTMLAudioElement | null>(null);
  const interim = useRef("");
  const finalIndex = useRef(0);
  const captured = useRef(false);
  const handlers = useRef({ append, preview, onRecording, pending });
  useEffect(() => {
    handlers.current = { append, preview, onRecording, pending };
  }, [append, preview, onRecording, pending]);
  useEffect(() => {
    let closed = false,
      retry = 0,
      timer: number;
    const configured = import.meta.env.VITE_WS_URL || API_URL || location.origin;
    const url = new URL(configured, location.href);
    url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
    url.pathname = path.replace("/public/", "/ws/").replace(/\/$/, "");
    url.search = "";
    function connect() {
      const ws = new WebSocket(url);
      socket.current = ws;
      ws.onmessage = (e) => {
        if (closed) return;
        const msg = JSON.parse(e.data);
        if (msg.state) cache.setQueryData([path + "details"], msg.state);
        if (msg.type === "interview.connected") {
          setStatus("Connected");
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
        setStatus(e.code === 1008 ? "Connection rejected" : "Offline · reconnecting");
        if (e.code === 1008) notify("Live connection rejected. Check that this interview link is still active.");
        wait(false);
        handlers.current.pending(false);
        // Browser dictation continues while the optional live socket reconnects.
        if (e.code !== 1008 && e.code !== 1000)
          timer = window.setTimeout(
            connect,
            Math.min(15000, 1000 * 2 ** retry++),
          );
      };
      ws.onerror = () => {
        if (!closed) notify("Live sync is unavailable. Browser transcription and answer submission can still work.");
      };
    }
    connect();
    return () => {
      closed = true;
      recordingState.current = false;
      pausedState.current = false;
      handlers.current.onRecording(false);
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
      notify("Live connection unavailable. Browser transcription is still available.");
      pending(false);
      return;
    }
    if (type !== "interviewer.speak") { wait(true); pending(true); }
    notify("");
    socket.current.send(
      JSON.stringify({ type, question_id: questionId, audio }),
    );
  }
  async function toggle() {
    if (recognition.current) {
      recordingState.current = false;
      pausedState.current = false;
      setPaused(false);
      record(false);
      onRecording(false);
      if (paused) {
        if (interim.current) handlers.current.append(interim.current);
        interim.current = ""; preview("");
        recognition.current = null;
        activeStream?.getTracks().forEach((track) => track.stop());
        setActiveStream(null);
      } else recognition.current.stop();
      notify("Recording stopped. Review your transcript and submit your answer.");
      return;
    }
    if (mic.current?.state === "recording" || mic.current?.state === "paused") {
      mic.current.stop();
      return;
    }
    let stream: MediaStream | undefined;
    if (browserSpeech) {
      try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); setActiveStream(stream); } catch { notify("Microphone permission was denied. Allow microphone access in your browser settings and try again."); return; }
      const Recognition = (window as unknown as { SpeechRecognition?: new () => BrowserRecognition; webkitSpeechRecognition?: new () => BrowserRecognition }).SpeechRecognition || (window as unknown as { webkitSpeechRecognition?: new () => BrowserRecognition }).webkitSpeechRecognition;
      if (!Recognition) { stream.getTracks().forEach((t) => t.stop()); setActiveStream(null); notify("Speech recognition is unavailable in this browser. Open this link in Chrome or Edge."); return; }
      const rec = new Recognition(); recognition.current = rec; rec.continuous = true; rec.interimResults = true; rec.lang = "en-IN";
      finalIndex.current = 0; interim.current = ""; captured.current = false; pausedState.current = false; setPaused(false);
      rec.onresult = (event) => {
        const spoken: string[] = [];
        for (let i = finalIndex.current; i < event.results.length; i++) {
          const result = event.results[i];
          if (result?.isFinal) { handlers.current.append(result[0].transcript); captured.current = true; finalIndex.current = i + 1; }
          else spoken.push(result[0].transcript);
        }
        interim.current = spoken.join(" ").trim();
        handlers.current.preview(interim.current);
      };
      rec.onerror = (event) => {
        const code = event.error || "unknown";
        notify(code === "not-allowed" || code === "service-not-allowed" ? `Speech recognition blocked (${code}). Allow microphone and speech access.` : `Speech recognition error (${code}). ${code === "no-speech" ? "Keep speaking; listening will restart." : "Try again or click Stop & transcribe."}`);
        if (code === "not-allowed" || code === "service-not-allowed") { recordingState.current = false; pausedState.current = false; setPaused(false); record(false); handlers.current.onRecording(false); stream?.getTracks().forEach((t) => t.stop()); setActiveStream(null); }
      };
      rec.onend = () => {
        if (recordingState.current && pausedState.current) {
          if (interim.current) { handlers.current.append(interim.current); captured.current = true; }
          interim.current = ""; handlers.current.preview("");
          return;
        }
        if (recordingState.current) {
          if (interim.current) { handlers.current.append(interim.current); captured.current = true; }
          interim.current = ""; handlers.current.preview("");
          finalIndex.current = 0;
          try { rec.start(); return; } catch { notify("Speech recognition stopped unexpectedly. Click Record answer to try again."); recordingState.current = false; record(false); handlers.current.onRecording(false); }
        }
        if (interim.current) { handlers.current.append(interim.current); captured.current = true; }
        interim.current = ""; handlers.current.preview("");
        if (!captured.current) notify("No speech was captured. Click Re-record and speak clearly.");
        recognition.current = null;
        stream?.getTracks().forEach((t) => t.stop()); setActiveStream(null);
        handlers.current.pending(false);
      };
      try { rec.start(); recordingState.current = true; record(true); onRecording(true); pending(false); notify("Listening… speak your answer, then click Stop & transcribe."); }
      catch { recognition.current = null; stream.getTracks().forEach((t) => t.stop()); setActiveStream(null); notify("Speech recognition could not start. Check your microphone permissions and try again."); }
      return;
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
      onRecording(true);
      pending(true);
      notify("Recording up to 45 seconds. Stop to transcribe.");
      const timer = window.setTimeout(() => {
        if (recorder.state === "recording") recorder.stop();
      }, 45000);
      recorder.onstop = () => {
        clearTimeout(timer);
        record(false);
        onRecording(false);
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
      pausedState.current = false;
      setPaused(false);
      onRecording(false);
      if (mic.current?.state === "recording") mic.current.stop();
      recognition.current?.stop();
    }
  }, [disabled]);
  return (
    <section>
      <VoiceWaveform stream={activeStream} active={recording && !paused} />
      <div className="flex flex-wrap gap-2">
        <button
          className="light"
          disabled={disabled || recording}
          onClick={() => send("interviewer.speak")}
        >
          <Volume2 />
          Read question
        </button>
        <button className="light" disabled={disabled || recording} onClick={() => { interim.current = ""; preview(""); reset(); notify("Ready to record a new answer."); }}>Re-record</button>
        <button
          disabled={!recording && (disabled || (waiting && !browserSpeech))}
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
          if (recording && recognition.current) {
            if (paused) {
              pausedState.current = false;
              try { recognition.current.start(); setPaused(false); onRecording(true); notify("Listening again…"); }
              catch { pausedState.current = true; notify("Could not resume speech recognition. Stop and re-record your answer."); }
            } else {
              pausedState.current = true; setPaused(true); onRecording(false); recognition.current.stop(); notify("Recording paused. Your microphone remains ready.");
            }
          } else if (mic.current?.state === "recording") { mic.current.pause(); setPaused(true); onRecording(false); }
          else if (mic.current?.state === "paused") { mic.current.resume(); setPaused(false); onRecording(true); }
          else if (player.current) { if (player.current.paused) void player.current.play().catch(() => notify("Playback unavailable.")); else player.current.pause(); }
          else if (window.speechSynthesis) { if (speechSynthesis.paused) speechSynthesis.resume(); else speechSynthesis.pause(); }
        }}>{recording ? paused ? "Resume recording" : "Pause recording" : "Pause / resume playback"}</button>
        <button className="light" onClick={() => { player.current?.pause(); window.speechSynthesis?.cancel(); }}>Stop playback</button>
      </div>
      <span className="voice-connection-status">{status}</span>
      <p role="status">
        {hint ||
          "Voice recording is transcribed in memory for HR review. Raw audio is discarded."}
      </p>
    </section>
  );
}
