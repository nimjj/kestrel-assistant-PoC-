import { useEffect, useRef, useState } from "react";

const EXAMPLES = [
  "What's below reorder level?",
  "Can we fulfil SO-1003?",
  "Can a customer return a hub 45 days after delivery?",
  "When are the hubs back in stock?",
  "Who is our contact at Bluepeak Retail?",
];

async function api(path, options) {
  const res = await fetch(`/api${path}`, options);
  let body = null;
  try {
    body = await res.json();
  } catch {
    /* non-JSON error body */
  }
  if (!res.ok) throw new Error(body?.detail || `Request failed (${res.status})`);
  return body;
}

export default function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [heard, setHeard] = useState(false); // transcript waiting for the user to confirm
  const [voiceBusy, setVoiceBusy] = useState("");
  const [recording, setRecording] = useState(false);
  const [health, setHealth] = useState(null);
  const recorder = useRef(null);
  const endRef = useRef(null);
  const inputRef = useRef(null);
  const fileRef = useRef(null);

  useEffect(() => {
    api("/health").then(setHealth).catch(() => setHealth({ status: "down" }));
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  useEffect(() => {
    if (!loading) return;
    setElapsed(0);
    const t = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, [loading]);

  async function send(text) {
    const q = (text ?? input).trim();
    if (!q || loading) return;
    const history = messages.filter((m) => !m.error).map((m) => ({ role: m.role, content: m.content }));
    setMessages((m) => [...m, { role: "user", content: q }]);
    setInput("");
    setHeard(false);
    setLoading(true);
    try {
      const r = await api("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: q, history }),
      });
      setMessages((m) => [...m, { role: "assistant", content: r.answer, sources: r.sources, smallTalk: r.routed_by === "small-talk" }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: e.message, error: true }]);
    } finally {
      setLoading(false);
    }
  }

  async function transcribe(blob, name) {
    setVoiceBusy("Transcribing…");
    try {
      const form = new FormData();
      form.append("file", blob, name);
      const r = await api("/transcribe", { method: "POST", body: form });
      if (!r.text) throw new Error("I couldn't hear any speech in that audio.");
      setInput(r.text);
      setHeard(true);
      setTimeout(() => inputRef.current?.focus(), 0);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: e.message, error: true }]);
    } finally {
      setVoiceBusy("");
    }
  }

  async function toggleMic() {
    if (recording) {
      recorder.current?.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      const chunks = [];
      rec.ondataavailable = (e) => chunks.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        setRecording(false);
        transcribe(new Blob(chunks, { type: rec.mimeType || "audio/webm" }), "recording.webm");
      };
      rec.start();
      recorder.current = rec;
      setRecording(true);
    } catch {
      setMessages((m) => [
        ...m,
        { role: "assistant", content: "Microphone not available. Allow mic access in the browser, or use Upload audio.", error: true },
      ]);
    }
  }

  function onFile(e) {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (f) transcribe(f, f.name);
  }

  const modelProblem =
    health && (health.status === "down" || !health.database || !health.ollama || !health.llm_ready);

  return (
    <div className="app">
      <header>
        <div>
          <h1>Kestrel Assistant</h1>
          <p>Ask about stock, orders, policies and customer contacts. Runs locally on this laptop.</p>
        </div>
        <span className={`pill ${health ? (modelProblem ? "bad" : "ok") : ""}`}>
          {!health ? "Checking…" : modelProblem ? "Not ready" : "Ready"}
        </span>
      </header>

      {modelProblem && (
        <div className="notice">
          {health.status === "down"
            ? "Can't reach the backend."
            : !health.database
              ? "Database is not reachable."
              : !health.ollama
                ? "Ollama is not running."
                : `Model ${health.llm_model} is not installed in Ollama.`}
        </div>
      )}

      <main>
        {messages.length === 0 && (
          <div className="empty">
            <h2>Try a question</h2>
            <div className="examples">
              {EXAMPLES.map((q) => (
                <button key={q} onClick={() => send(q)} disabled={loading}>
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role} ${m.error ? "error" : ""}`}>
            <div className="bubble">{m.content}</div>
            {m.role === "assistant" && !m.error && !m.smallTalk && (
              <div className="source">Source: {m.sources?.length ? m.sources.join(" · ") : "no data source used"}</div>
            )}
          </div>
        ))}

        {loading && (
          <div className="msg assistant">
            <div className="bubble loading">
              <span className="dots"><i /><i /><i /></span>
              Thinking… {elapsed}s
              {elapsed > 10 && <small> (the model runs on this laptop, so this can take a little while)</small>}
            </div>
          </div>
        )}
        <div ref={endRef} />
      </main>

      {messages.length > 0 && (
        <div className="chips">
          {EXAMPLES.map((q) => (
            <button key={q} onClick={() => send(q)} disabled={loading}>
              {q}
            </button>
          ))}
        </div>
      )}

      <footer>
        {(heard || voiceBusy) && (
          <div className="heard">
            {voiceBusy || "Here is what I heard. Check it, edit if needed, then press Send."}
            {heard && !voiceBusy && (
              <button className="link" onClick={() => { setHeard(false); setInput(""); }}>
                Discard
              </button>
            )}
          </div>
        )}
        <div className="row">
          <textarea
            ref={inputRef}
            rows={1}
            value={input}
            placeholder="Ask a question…"
            onChange={(e) => { setInput(e.target.value); }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send();
              }
            }}
            disabled={loading}
          />
          <button
            className={`icon ${recording ? "rec" : ""}`}
            onClick={toggleMic}
            disabled={loading || !!voiceBusy}
            title={recording ? "Stop recording" : "Record a question"}
            aria-label={recording ? "Stop recording" : "Record a question"}
          >
            {recording ? "■ Stop" : "🎤 Mic"}
          </button>
          <button className="icon" onClick={() => fileRef.current?.click()} disabled={loading || !!voiceBusy}>
            Upload audio
          </button>
          <input ref={fileRef} type="file" accept="audio/*" hidden onChange={onFile} />
          <button className="send" onClick={() => send()} disabled={loading || !input.trim()}>
            Send
          </button>
        </div>
      </footer>
    </div>
  );
}
