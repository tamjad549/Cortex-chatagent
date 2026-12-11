import { useEffect, useRef, useState } from "react";
import "./App.css";

const API = "http://127.0.0.1:8000";

const WELCOME = {
  role: "bot",
  text: "Assalam o Alaikum! Main Cortex AI Academy ka AI assistant hoon. Courses ya admissions ke baare mein kya poochna chahte hain?",
};

const SUGGESTIONS = [
  "Cortex AI Academy ke courses kya hain?",
  "ML Foundations ki fee kitni hai?",
  "Kya fees installments mein de sakte hain?",
  "Mujhe insaan se baat karni hai",
];

const fmt = (d) =>
  new Date(d || Date.now()).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

function getSessionId() {
  let s = sessionStorage.getItem("cortex_sid");
  if (!s) {
    s = "web-" + Math.random().toString(36).slice(2, 10);
    sessionStorage.setItem("cortex_sid", s);
  }
  return s;
}

function Store() {
  const items = [
    ["🐍", "Python for AI"],
    ["📊", "Machine Learning"],
    ["🧠", "Deep Learning"],
    ["✨", "Generative AI & LLMs"],
  ];
  return (
    <div className="store">
      <nav className="nav">
        <div className="logo">Cortex AI Academy</div>
        <div className="links"><span>Home</span><span>Courses</span><span>Admissions</span><span>Contact</span></div>
      </nav>
      <section className="hero">
        <h1>Learn AI and Machine Learning</h1>
        <p>Learn practical AI skills in Lahore and online. Sawal hai? Neeche chat se poochein.</p>
      </section>
      <section className="grid">
        {items.map(([icon, name]) => (
          <div className="product" key={name}>
            <div className="picon">{icon}</div>
            <h3>{name}</h3>
            <span>Explore course</span>
          </div>
        ))}
      </section>
    </div>
  );
}

export default function App() {
  const [open, setOpen] = useState(true);
  const [messages, setMessages] = useState([{ ...WELCOME, time: fmt() }]);
  const [input, setInput] = useState("");
  const [status, setStatus] = useState("bot");
  const [loading, setLoading] = useState(false);
  const sid = useRef(getSessionId());
  const lastId = useRef(0);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  // Restore the conversation after a page refresh
  useEffect(() => {
    (async () => {
      try {
        const r = await fetch(`${API}/sessions/${sid.current}/messages`);
        if (!r.ok) return;
        const data = await r.json();
        if (!data.messages.length) return;
        lastId.current = Math.max(...data.messages.map((m) => m.id));
        const history = data.messages.map((m) => ({ role: m.role, text: m.text, time: fmt(m.created_at) }));
        setMessages([{ ...WELCOME, time: fmt() }, ...history]);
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
          const agentMsgs = fresh
            .filter((m) => m.role === "agent")
            .map((m) => ({ role: "agent", text: m.text, time: fmt(m.created_at) }));
          if (agentMsgs.length) setMessages((prev) => [...prev, ...agentMsgs]);
        }
        if (data.status === "resolved") {
          setMessages((prev) => [
            ...prev,
            { role: "bot", text: "Chat closed by the agent. You can ask me anything else.", time: fmt() },
          ]);
          setStatus("bot");
        }
      } catch {
        /* retry on next tick */
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [status]);

  async function send(raw) {
    const text = raw.trim();
    if (!text || loading) return;
    setInput("");
    setMessages((prev) => [...prev, { role: "customer", text, time: fmt() }]);
    setLoading(true);
    try {
      const r = await fetch(`${API}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, session_id: sid.current, channel: "web" }),
      });
      if (!r.ok) throw new Error("bad response");
      const data = await r.json();
      setMessages((prev) => [...prev, { role: "bot", text: data.answer, sources: data.sources, time: fmt() }]);
      setStatus(data.status);
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: "bot", text: "Server se connection nahi ho raha. Thori der baad try karein.", time: fmt() },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      <Store />

      {!open && (
        <button className="launcher" onClick={() => setOpen(true)} aria-label="Open chat">
          💬
        </button>
      )}

      {open && (
        <div className="widget">
          <div className="header">
            <div className="avatar">{status === "handoff" ? "👤" : "🤖"}</div>
            <div className="htext">
              <strong>Cortex AI Support</strong>
              <small>
                <span className="dot" />
                {status === "handoff" ? "Human agent" : "AI assistant • Online"}
              </small>
            </div>
            <button className="close" onClick={() => setOpen(false)} aria-label="Close">×</button>
          </div>

          {status === "handoff" && (
            <div className="banner">Aap ek human agent se connected hain. Jawab ka intezar karein.</div>
          )}

          <div className="messages">
            {messages.map((m, i) => (
              <div key={i} className={`row ${m.role}`}>
                <div className={`msg ${m.role}`} dir="auto">
                  {m.role === "agent" && <span className="tag">Agent</span>}
                  {m.text}
                  {m.sources?.length > 0 && <span className="src">Source: {m.sources.join(", ")}</span>}
                </div>
                <span className="time">{m.time}</span>
              </div>
            ))}

            {messages.length === 1 && !loading && (
              <div className="chips">
                {SUGGESTIONS.map((s) => (
                  <button key={s} onClick={() => send(s)}>{s}</button>
                ))}
              </div>
            )}

            {loading && (
              <div className="row bot">
                <div className="msg bot typing"><i /><i /><i /></div>
              </div>
            )}
            <div ref={endRef} />
          </div>

          <form className="composer" onSubmit={(e) => { e.preventDefault(); send(input); }}>
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Apna sawal likhein..."
              dir="auto"
            />
            <button type="submit" disabled={loading || !input.trim()}>➤</button>
          </form>
        </div>
      )}
    </>
  );
}
