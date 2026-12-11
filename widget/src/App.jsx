import { useEffect, useRef, useState } from "react";
import "./App.css";

const API = "http://127.0.0.1:8000";
const WELCOME = { role: "bot", text: "Assalam o Alaikum! Main Al-Noor Electronics ka assistant hoon. Aap kya poochna chahte hain?" };
function getSessionId() {
  let s = sessionStorage.getItem("cortex_sid");
  if (!s) {
    s = "web-" + Math.random().toString(36).slice(2, 10);
    sessionStorage.setItem("cortex_sid", s);
  }s
  return s;
}

export default function App() {
  const [open, setOpen] = useState(true);
  const [messages, setMessages] = useState([
    { role: "bot", text: "Assalam o Alaikum! Main Al-Noor Electronics ka assistant hoon. Aap kya poochna chahte hain?" },
  ]);
  const [input, setInput] = useState("");
  const [status, setStatus] = useState("bot");
  const [loading, setLoading] = useState(false);
  const sid = useRef(getSessionId());
  const lastId = useRef(0);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

    // Restore the conversation after a page refresh
  useEffect(() => {
    (async () => {
      try {
        const r = await fetch(`${API}/sessions/${sid.current}/messages`);
        if (!r.ok) return;
        const data = await r.json();
        if (!data.messages.length) return;
        lastId.current = Math.max(...data.messages.map((m) => m.id));
        const history = data.messages.map((m) => ({ role: m.role, text: m.text }));
        setMessages([WELCOME, ...history]);
        setStatus(data.status === "handoff" ? "handoff" : "bot");
      } catch {
        /* server down, keep the welcome message */
      }
    })();
  }, []);
  // While a human is handling the chat, poll for agent replies
  useEffect(() => {
    if (status !== "handoff") return;
    const timer = setInterval(async () => {
      try {
        const r = await fetch(`${API}/sessions/${sid.current}/messages?after_id=${lastId.current}`);
        if (!r.ok) return;
        const data = await r.json();
        const fresh = data.messages;
        if (fresh.length) {
          lastId.current = Math.max(...fresh.map((m) => m.id));
          const agentMsgs = fresh.filter((m) => m.role === "agent").map((m) => ({ role: "agent", text: m.text }));
          if (agentMsgs.length) setMessages((prev) => [...prev, ...agentMsgs]);
        }
        if (data.status === "resolved") {
          setMessages((prev) => [...prev, { role: "bot", text: "Chat closed by the agent. You can ask me anything else." }]);
          setStatus("bot");
        }
      } catch {
        /* ignore, retry on next tick */
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [status]);

  async function send(e) {
    e.preventDefault();
    const text = input.trim();
    if (!text || loading) return;
    setInput("");
    setMessages((prev) => [...prev, { role: "customer", text }]);
    setLoading(true);
    try {
      const r = await fetch(`${API}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, session_id: sid.current, channel: "web" }),
      });
      if (!r.ok) throw new Error("bad response");
      const data = await r.json();
      setMessages((prev) => [...prev, { role: "bot", text: data.answer, sources: data.sources }]);
      setStatus(data.status);
    } catch {
      setMessages((prev) => [...prev, { role: "bot", text: "Server se connection nahi ho raha. Thori der baad try karein." }]);
    } finally {
      setLoading(false);
    }
  }

  if (!open) {
    return <button className="bubble" onClick={() => setOpen(true)}>Chat</button>;
  }

  return (
    <div className="widget">
      <div className="header">
        <div>
          <strong>Al-Noor Support</strong>
          <small>{status === "handoff" ? "Human agent" : "AI assistant"}</small>
        </div>
        <button onClick={() => setOpen(false)} aria-label="Close">×</button>
      </div>

      <div className="messages">
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`} dir="auto">
            {m.role === "agent" && <span className="tag">Agent</span>}
            {m.text}
            {m.sources?.length > 0 && <span className="src">Source: {m.sources.join(", ")}</span>}
          </div>
        ))}
        {loading && <div className="msg bot typing">...</div>}
        <div ref={endRef} />
      </div>

      <form className="composer" onSubmit={send}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="Apna sawal likhein..." dir="auto" />
        <button type="submit" disabled={loading}>Send</button>
      </form>
    </div>
  );
}