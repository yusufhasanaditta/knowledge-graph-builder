"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { API_URL } from "./api";

/* ------------------------------------------------------------------ browser speech (free, no key) */
type SR = {
  continuous: boolean; interimResults: boolean; lang: string;
  onresult: ((e: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
  onend: (() => void) | null; onerror: ((e: { error: string }) => void) | null;
  start(): void; stop(): void;
};
const getSR = (): (new () => SR) | null => {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: new () => SR; webkitSpeechRecognition?: new () => SR };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
};
export const browserSpeechSupported = () => getSR() !== null;

/* ------------------------------------------------------------------ frame diffing */
const SAMPLE_W = 64;
const SAMPLE_H = 36;
const DIFF_THRESHOLD = 0.1; // skip upload when < 10 % of pixels changed
const PIXEL_DELTA = 24;

function grayscale(ctx: CanvasRenderingContext2D): Uint8Array {
  const { data } = ctx.getImageData(0, 0, SAMPLE_W, SAMPLE_H);
  const out = new Uint8Array(SAMPLE_W * SAMPLE_H);
  for (let i = 0; i < out.length; i++) out[i] = (data[i * 4] * 0.299 + data[i * 4 + 1] * 0.587 + data[i * 4 + 2] * 0.114) | 0;
  return out;
}

export function diffRatio(a: Uint8Array, b: Uint8Array) {
  let changed = 0;
  for (let i = 0; i < a.length; i++) if (Math.abs(a[i] - b[i]) > PIXEL_DELTA) changed++;
  return changed / a.length;
}

async function post(path: string, form: FormData) {
  const res = await fetch(`${API_URL}${path}`, {
    method: "POST", body: form, credentials: "include", headers: { "X-Requested-With": "kgb" },
  });
  if (!res.ok) throw new Error(`${res.status}`);
}

interface Options {
  sessionId: string;
  speaker: string;
  sessionTime: () => number;
  sendText: (text: string, speaker: string, ts: number) => void;
  serverStt: boolean;
}

export function useCapture({ sessionId, speaker, sessionTime, sendText, serverStt }: Options) {
  const [micOn, setMicOn] = useState(false);
  const [screenOn, setScreenOn] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [framesSent, setFramesSent] = useState(0);
  const [framesSkipped, setFramesSkipped] = useState(0);

  const speakerRef = useRef(speaker);
  useEffect(() => {
    speakerRef.current = speaker;
  }, [speaker]);

  const srRef = useRef<SR | null>(null);
  const micStream = useRef<MediaStream | null>(null);
  const recTimer = useRef<ReturnType<typeof setInterval> | null>(null);
  const screenStream = useRef<MediaStream | null>(null);
  const screenTimer = useRef<ReturnType<typeof setInterval> | null>(null);

  /* ---------------- microphone ---------------- */
  const stopMic = useCallback(() => {
    if (srRef.current) {
      const sr = srRef.current;
      srRef.current = null;
      sr.onend = null;
      sr.stop();
    }
    if (recTimer.current) clearInterval(recTimer.current);
    micStream.current?.getTracks().forEach((t) => t.stop());
    micStream.current = null;
    setInterim("");
    setMicOn(false);
  }, []);

  const startMic = useCallback(async () => {
    setError(null);
    if (serverStt) {
      // Groq Whisper path: record standalone 6 s WebM segments (restart recorder so each is decodable).
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
        micStream.current = stream;
        const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "audio/webm";
        const segment = () => {
          if (!micStream.current) return;
          const rec = new MediaRecorder(stream, { mimeType: mime });
          const startedAt = sessionTime();
          const chunks: Blob[] = [];
          rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
          rec.onstop = () => {
            const blob = new Blob(chunks, { type: "audio/webm" });
            if (blob.size < 2000) return;
            const fd = new FormData();
            fd.append("file", blob, "chunk.webm");
            fd.append("offset_sec", String(startedAt));
            fd.append("speaker", speakerRef.current);
            post(`/api/sessions/${sessionId}/audio`, fd).catch(() => setError("Speech-to-text upload failed; retrying next chunk."));
          };
          rec.start();
          setTimeout(() => rec.state !== "inactive" && rec.stop(), 6000);
        };
        segment();
        recTimer.current = setInterval(segment, 6000);
        setMicOn(true);
      } catch {
        setError("Microphone permission was denied.");
      }
      return;
    }
    const SRClass = getSR();
    if (!SRClass) {
      setError("This browser has no built-in speech recognition. Use Chrome or Edge, or add a free Groq key.");
      return;
    }
    const sr = new SRClass();
    sr.continuous = true;
    sr.interimResults = true;
    sr.lang = "en-US";
    sr.onresult = (e) => {
      let partial = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i];
        const text = r[0].transcript.trim();
        if (r.isFinal && text) sendText(text, speakerRef.current, sessionTime());
        else partial += text + " ";
      }
      setInterim(partial.trim());
    };
    sr.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        setError("Microphone permission was denied.");
        stopMic();
      }
    };
    sr.onend = () => srRef.current === sr && sr.start(); // Chrome ends sessions periodically; keep listening
    srRef.current = sr;
    try {
      sr.start();
      setMicOn(true);
    } catch {
      setError("Could not start speech recognition.");
    }
  }, [serverStt, sessionId, sessionTime, sendText, stopMic]);

  /* ---------------- screen share (slow path) ---------------- */
  const stopScreen = useCallback(() => {
    if (screenTimer.current) clearInterval(screenTimer.current);
    screenStream.current?.getTracks().forEach((t) => t.stop());
    screenStream.current = null;
    setScreenOn(false);
  }, []);

  const startScreen = useCallback(async () => {
    setError(null);
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: 2 }, audio: false });
    } catch {
      setError("Screen sharing was cancelled or denied.");
      return;
    }
    screenStream.current = stream;
    stream.getVideoTracks()[0].addEventListener("ended", stopScreen);
    const video = document.createElement("video");
    video.muted = true;
    video.srcObject = stream;
    await video.play();
    const small = Object.assign(document.createElement("canvas"), { width: SAMPLE_W, height: SAMPLE_H });
    const sctx = small.getContext("2d", { willReadFrequently: true })!;
    let last: Uint8Array | null = null;

    const tick = async () => {
      if (!video.videoWidth) return;
      sctx.drawImage(video, 0, 0, SAMPLE_W, SAMPLE_H);
      const cur = grayscale(sctx);
      const ratio = last ? diffRatio(last, cur) : 1;
      if (ratio < DIFF_THRESHOLD) {
        setFramesSkipped((n) => n + 1);
        return;
      }
      last = cur;
      const scale = Math.min(1, 1280 / video.videoWidth);
      const big = Object.assign(document.createElement("canvas"), {
        width: Math.round(video.videoWidth * scale), height: Math.round(video.videoHeight * scale),
      });
      big.getContext("2d")!.drawImage(video, 0, 0, big.width, big.height);
      const blob = await new Promise<Blob | null>((r) => big.toBlob(r, "image/jpeg", 0.7));
      if (!blob) return;
      const fd = new FormData();
      fd.append("file", blob, "frame.jpg");
      fd.append("diff_ratio", ratio.toFixed(3));
      post(`/api/sessions/${sessionId}/frames`, fd)
        .then(() => setFramesSent((n) => n + 1))
        .catch(() => setError("Frame upload failed."));
    };
    void tick();
    screenTimer.current = setInterval(tick, 4000);
    setScreenOn(true);
  }, [sessionId, stopScreen]);

  useEffect(() => () => {
    stopMic();
    stopScreen();
  }, [stopMic, stopScreen]);

  return { micOn, screenOn, interim, error, framesSent, framesSkipped, startMic, stopMic, startScreen, stopScreen, setError };
}
