import { useEffect, useRef } from "react";

type Props = { stream: MediaStream | null; active: boolean };

export function VoiceWaveform({ stream, active }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const context = element.getContext("2d");
    if (!context) return;
    const audio = active && stream ? new AudioContext() : null;
    const analyser = audio?.createAnalyser() ?? null;
    const source = audio && analyser && stream ? audio.createMediaStreamSource(stream) : null;
    if (analyser) { analyser.fftSize = 256; source?.connect(analyser); }
    const values = new Uint8Array(analyser?.frequencyBinCount ?? 128);
    let frame = 0;
    const draw = () => {
      const ratio = window.devicePixelRatio || 1;
      const width = element.clientWidth || 320, height = 72;
      if (element.width !== width * ratio || element.height !== height * ratio) {
        element.width = width * ratio; element.height = height * ratio;
      }
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, width, height);
      context.strokeStyle = "#10b981"; context.shadowColor = "#14b8a6"; context.shadowBlur = active ? 12 : 4;
      context.lineWidth = 2; context.beginPath();
      for (let x = 0; x <= width; x += 2) {
        const sample = analyser && active ? ((analyser.getByteTimeDomainData(values), values[Math.floor(x / width * values.length)] - 128) / 128) : 0;
        const y = height / 2 + sample * (height * 0.38);
        x === 0 ? context.moveTo(x, y) : context.lineTo(x, y);
      }
      context.stroke();
      frame = requestAnimationFrame(draw);
    };
    draw();
    return () => { cancelAnimationFrame(frame); source?.disconnect(); analyser?.disconnect(); void audio?.close(); };
  }, [stream, active]);
  return <canvas ref={canvas} aria-label={active ? "Live microphone waveform" : "Microphone idle"} style={{ width: "100%", height: 72, display: "block" }} />;
}
