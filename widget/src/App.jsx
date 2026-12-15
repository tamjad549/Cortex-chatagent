import { useEffect, useRef, useState } from "react";
import "./App.css";

const DEFAULT_API = import.meta.env.DEV
  ? "https://cortex-chatagent-production-0b712d36.up.railway.app"
  : "https://cortex-chatagent-production-0b712d36.up.railway.app";
const configuredApi = import.meta.env.VITE_API_URL?.trim().replace(/\/+$/, "");

function isProductionApiUrl(value) {
  try {
    const url = new URL(value);
    const hostname = url.hostname.replace(/^\[|\]$/g, "");
    const isLoopback =
      hostname === "localhost" ||
      hostname.endsWith(".localhost") ||
      hostname === "::1" ||
      /^127(?:\.\d{1,3}){3}$/.test(hostname);
    return url.protocol === "https:" && !isLoopback;
  } catch {
    return false;
  }
}

const API =
  configuredApi && (import.meta.env.DEV || isProductionApiUrl(configuredApi))
    ? configuredApi
    : DEFAULT_API;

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

const COURSES = [
  { icon: "PY", title: "Python for AI", duration: "6 weeks", fee: "Rs 15,000", description: "Build a confident Python foundation and learn how it powers everyday AI workflows.", tags: ["Python", "Beginner friendly"] },
  { icon: "ML", title: "Machine Learning", duration: "8 weeks", fee: "Rs 25,000", description: "Learn core ML ideas, train your first models, and understand how to evaluate them.", tags: ["Scikit-learn", "Projects"] },
  { icon: "DL", title: "Deep Learning", duration: "8 weeks", fee: "Rs 30,000", description: "Explore neural networks and practical deep learning with the PyTorch ecosystem.", tags: ["PyTorch", "Neural networks"] },
  { icon: "AI", title: "Generative AI & LLMs", duration: "8 weeks", fee: "Rs 35,000", description: "Create LLM applications with retrieval augmented generation, LangChain, and FastAPI.", tags: ["RAG", "LLM apps"] },
  { icon: "CB", title: "AI Career Bootcamp", duration: "6 months", fee: "Rs 120,000", description: "A guided learning path that brings programming, machine learning, and portfolio projects together.", tags: ["Career focused", "Portfolio"] },
];

const NAV_ITEMS = [
  ["Home", "home"],
  ["About", "about"],
  ["Courses", "courses"],
  ["Admissions", "admissions"],
  ["Contact", "contact"],
];

const fmt = (d) =>
  new Date(d || Date.now()).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

function createSessionId() {
  const s = "web-" + Math.random().toString(36).slice(2, 10);
  sessionStorage.setItem("cortex_sid", s);
  return s;
}

function getSessionId() {
  return sessionStorage.getItem("cortex_sid") || createSessionId();
}

function getInitialTheme() {
  const saved = localStorage.getItem("cortex-theme");
  if (saved === "light" || saved === "dark") return saved;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function Store({ theme, onToggleTheme, activeSection, onNavigate, menuOpen, onToggleMenu }) {
  return (
    <header className="site-header">
      <div className="nav-wrap">
        <a className="brand" href="#home" onClick={() => onNavigate("home")} aria-label="Cortex AI Academy home">
          <span className="brand-mark">C</span>
          <span>Cortex <b>AI Academy</b></span>
        </a>
        <button className="mobile-menu-button" type="button" onClick={onToggleMenu} aria-expanded={menuOpen} aria-label={menuOpen ? "Close navigation menu" : "Open navigation menu"}>
          <span /><span /><span />
        </button>
        <nav className={`main-nav ${menuOpen ? "is-open" : ""}`} aria-label="Main navigation">
          {NAV_ITEMS.map(([label, id]) => (
            <a key={id} className={activeSection === id ? "active" : ""} href={`#${id}`} onClick={() => onNavigate(id)}>{label}</a>
          ))}
          <button className="theme-toggle" type="button" onClick={onToggleTheme} aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`} title={`Switch to ${theme === "light" ? "dark" : "light"} theme`}>
            <span aria-hidden="true">{theme === "light" ? "☾" : "☀"}</span>
            <span className="theme-label">{theme === "light" ? "Dark" : "Light"}</span>
          </button>
          <a className="admin-link" href={`${API}/admin`} target="_blank" rel="noreferrer">Admin Panel <span aria-hidden="true">↗</span></a>
        </nav>
      </div>
    </header>
  );
}

function HeroArt() {
  return (
    <div className="hero-art" aria-label="Illustration of an AI neural network" role="img">
      <div className="art-glow" />
      <svg className="network-lines" viewBox="0 0 520 430" fill="none" aria-hidden="true">
        <path d="M105 105 226 160 365 82M105 105l22 180 99-125m0 0 50 153 89-231m-139 78 145 153 94-135M127 285l148 28 145-125M365 82l50 106" />
      </svg>
      <div className="art-orbit orbit-one" /><div className="art-orbit orbit-two" />
      <div className="art-node node-one">01</div><div className="art-node node-two">AI</div>
      <div className="art-node node-three">ML</div><div className="art-node node-four">02</div>
      <div className="art-node node-five">✦</div><div className="art-node node-six">03</div>
      <div className="art-center"><span className="center-spark">✳</span><strong>INTELLIGENCE</strong><small>LEARN · BUILD · CREATE</small></div>
      <div className="art-label label-top"><span className="label-dot" /> MODEL TRAINING <b>ACTIVE</b></div>
      <div className="art-label label-bottom"><span className="label-bars"><i /><i /><i /><i /></span> Learning in progress</div>
    </div>
  );
}

export default function App() {
  const [theme, setTheme] = useState(getInitialTheme);
  const [activeSection, setActiveSection] = useState("home");
  const [menuOpen, setMenuOpen] = useState(false);
  const [selectedCourse, setSelectedCourse] = useState("");
  const [formSent, setFormSent] = useState(false);
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([{ ...WELCOME, time: fmt() }]);
  const [input, setInput] = useState("");
  const [status, setStatus] = useState("bot");
  const [loading, setLoading] = useState(false);
  const sid = useRef(getSessionId());
  const lastId = useRef(0);
  const endRef = useRef(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("cortex-theme", theme);
  }, [theme]);

  useEffect(() => {
    const sections = NAV_ITEMS.map(([, id]) => document.getElementById(id)).filter(Boolean);
    const observer = new IntersectionObserver((entries) => {
      const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
      if (visible) setActiveSection(visible.target.id);
    }, { rootMargin: "-25% 0px -60% 0px", threshold: [0, 0.2, 0.5] });
    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  // Restore the conversation after a page refresh.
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
        /* Keep the welcome message while the server is unavailable. */
      }
    })();
  }, []);

  // While a human is handling the chat, poll for agent replies.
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
          setMessages((prev) => [...prev, { role: "bot", text: "Chat closed by the agent. You can ask me anything else.", time: fmt() }]);
          setStatus("bot");
        }
      } catch {
        /* Retry on the next poll. */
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
      setMessages((prev) => [...prev, { role: "bot", text: "Server se connection nahi ho raha. Thori der baad try karein.", time: fmt() }]);
    } finally {
      setLoading(false);
    }
  }

  function resetChat() {
    sid.current = createSessionId();
    lastId.current = 0;
    setStatus("bot");
    setMessages([{ ...WELCOME, time: fmt() }]);
  }

  function navigateTo(id) {
    setActiveSection(id);
    setMenuOpen(false);
  }

  function exploreCourse(courseName) {
    setSelectedCourse(courseName);
    setFormSent(false);
    document.getElementById("contact")?.scrollIntoView({ behavior: "smooth" });
  }

  function submitInquiry(event) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const name = String(data.get("name") || "").trim();
    const email = String(data.get("email") || "").trim();
    const course = String(data.get("course") || "General admission inquiry");
    const note = String(data.get("message") || "").trim();
    const subject = encodeURIComponent(`Admissions inquiry: ${course}`);
    const body = encodeURIComponent(`Hello Cortex AI Academy,\n\nMy name is ${name}.\nEmail: ${email}\nCourse: ${course}\n\n${note}`);
    window.location.href = `mailto:info@cortexaiacademy.pk?subject=${subject}&body=${body}`;
    setFormSent(true);
  }

  return (
    <div className="site-shell">
      <Store
        theme={theme}
        onToggleTheme={() => setTheme((current) => current === "light" ? "dark" : "light")}
        activeSection={activeSection}
        onNavigate={navigateTo}
        menuOpen={menuOpen}
        onToggleMenu={() => setMenuOpen((value) => !value)}
      />

      <main>
        <section className="hero-section section-anchor" id="home">
          <div className="hero-copy">
            <div className="eyebrow"><span className="eyebrow-line" /> AI EDUCATION · LAHORE + ONLINE</div>
            <h1>Learn AI.<br />Build Intelligence.<br /><span>Shape the Future.</span></h1>
            <p className="hero-description">Professional AI, Machine Learning, and Generative AI education for curious minds ready to make what comes next.</p>
            <div className="hero-actions">
              <a className="button button-primary" href="#courses" onClick={() => navigateTo("courses")}>Explore courses <span aria-hidden="true">↗</span></a>
              <a className="button button-secondary" href="#contact" onClick={() => navigateTo("contact")}>Contact admissions</a>
            </div>
            <div className="hero-proof"><div className="proof-avatars"><span>C</span><span>AI</span><span>ML</span></div><p><strong>Learn by building</strong><br />Practical skills. Real projects.</p></div>
          </div>
          <HeroArt />
          <a className="scroll-cue" href="#about" aria-label="Scroll to about Cortex AI Academy"><span /> Scroll to explore</a>
        </section>

        <section className="trust-strip" aria-label="Learning highlights">
          <span>PYTHON</span><i /><span>MACHINE LEARNING</span><i /><span>DEEP LEARNING</span><i /><span>GENERATIVE AI</span><i /><span>PROJECT BASED</span>
        </section>

        <section className="section about-section section-anchor" id="about">
          <div className="section-heading">
            <div><div className="eyebrow"><span className="eyebrow-line" /> ABOUT THE ACADEMY</div><h2>Make the future<br />something you <span>build.</span></h2></div>
            <p>Cortex AI Academy helps learners move from curiosity to capability with clear teaching, hands-on practice, and a community that keeps learning human.</p>
          </div>
          <div className="about-grid">
            <article className="about-card about-featured"><div className="card-number">01 / LEARN</div><div className="about-icon icon-learn">&lt;/&gt;</div><h3>Understand the ideas</h3><p>Start with strong foundations in programming, data, and the machine learning concepts behind modern AI.</p><a href="#courses" onClick={() => navigateTo("courses")}>Find your starting point <span>↗</span></a></article>
            <article className="about-card"><div className="card-number">02 / BUILD</div><div className="about-icon icon-build">◈</div><h3>Practice through projects</h3><p>Turn lessons into working models and applications, with guided exercises at every step.</p></article>
            <article className="about-card"><div className="card-number">03 / GROW</div><div className="about-icon icon-grow">↗</div><h3>Take your next step</h3><p>Get support with your portfolio, CV, and interview practice as you plan what comes after class.</p></article>
          </div>
          <div className="location-band"><span className="location-mark">⌖</span><div><strong>Learn in Lahore or online</strong><p>Gulberg III campus · weekday evenings · weekend classes</p></div><a href="#contact" onClick={() => navigateTo("contact")}>Plan a visit <span>↗</span></a></div>
        </section>

        <section className="section courses-section section-anchor" id="courses">
          <div className="section-heading courses-heading">
            <div><div className="eyebrow"><span className="eyebrow-line" /> FIND YOUR NEXT SKILL</div><h2>Courses built for<br /><span>real momentum.</span></h2></div>
            <p>Learn at a steady pace, put ideas into practice, and leave with a clearer sense of what you can build next.</p>
          </div>
          <div className="course-grid">
            {COURSES.map((course, index) => (
              <article className={`course-card ${index === 3 ? "course-featured" : ""}`} key={course.title}>
                <div className="course-card-top"><span className="course-icon">{course.icon}</span><span className="course-duration">{course.duration}</span></div>
                <h3>{course.title}</h3><p>{course.description}</p>
                <div className="course-tags">{course.tags.map((tag) => <span key={tag}>{tag}</span>)}</div>
                <div className="course-card-bottom"><div><small>COURSE FEE</small><strong>{course.fee}</strong></div><button type="button" onClick={() => exploreCourse(course.title)} aria-label={`Ask about ${course.title}`}>↗</button></div>
              </article>
            ))}
          </div>
          <p className="course-note">Not sure where to begin? <button type="button" onClick={() => { setOpen(true); setInput("Which course should I start with?"); }}>Ask the academy assistant</button></p>
        </section>

        <section className="pathway-section">
          <div className="pathway-inner"><div className="pathway-copy"><div className="eyebrow eyebrow-light"><span className="eyebrow-line" /> LEARN WITH PURPOSE</div><h2>Skills are built<br />one project at a time.</h2><p>Explore a learning path that pairs useful theory with practical work. Ask us about the two-month internship and current project opportunities.</p><a className="button button-light" href="#contact" onClick={() => navigateTo("contact")}>Talk to admissions <span>↗</span></a></div><div className="pathway-steps"><div><span>01</span><strong>Learn the tools</strong><small>Python · data · models</small></div><div><span>02</span><strong>Make something</strong><small>Projects · practice · feedback</small></div><div><span>03</span><strong>Show your work</strong><small>Portfolio · CV · mock interviews</small></div></div><div className="pathway-orb" aria-hidden="true"><span>CA</span></div></div>
        </section>

        <section className="section admissions-section section-anchor" id="admissions">
          <div className="section-heading"><div><div className="eyebrow"><span className="eyebrow-line" /> ADMISSIONS, MADE CLEAR</div><h2>A clear path<br />to <span>get started.</span></h2></div><p>We want the practical details to feel simple. Get in touch if you would like help choosing a course or planning your schedule.</p></div>
          <div className="admissions-grid">
            <article className="admissions-card admissions-main"><span className="admissions-number">01</span><h3>Start with a conversation</h3><p>Join a free demo class, ask questions, and find out which course fits your experience and goals.</p><a href="#contact" onClick={() => navigateTo("contact")}>Request a demo class <span>↗</span></a></article>
            <article className="admissions-card"><span className="admissions-number">02</span><h3>Flexible ways to pay</h3><p>Registration is Rs 2,000. Course fees can be split into 2–3 installments; the bootcamp allows up to 6.</p><div className="payment-tags"><span>JazzCash</span><span>Easypaisa</span><span>Bank</span><span>Cash</span></div></article>
            <article className="admissions-card"><span className="admissions-number">03</span><h3>Support for learners</h3><p>Eligible students receive 15% off and groups receive 10% off. Ask admissions about the three-day refund window and certificate requirements.</p><small>Certificate eligibility: at least 75% class attendance</small></article>
          </div>
          <div className="schedule-row"><div><span className="schedule-icon">◷</span><strong>Find a time that works</strong></div><p>Weekdays <b>6–8 PM</b></p><p>Weekends <b>11 AM–2 PM</b></p><a href="#contact" onClick={() => navigateTo("contact")}>Ask about availability <span>↗</span></a></div>
        </section>

        <section className="section contact-section section-anchor" id="contact">
          <div className="contact-copy"><div className="eyebrow"><span className="eyebrow-line" /> YOUR NEXT CHAPTER STARTS HERE</div><h2>Let's talk about<br /><span>what you'll build.</span></h2><p>Tell us what you are interested in. Our admissions team can help you find a course, class time, or demo session.</p>
            <div className="contact-detail"><span className="contact-detail-icon">@</span><div><small>EMAIL</small><a href="mailto:info@cortexaiacademy.pk">info@cortexaiacademy.pk</a></div></div>
            <div className="contact-detail"><span className="contact-detail-icon">☎</span><div><small>CALL OR WHATSAPP</small><a href="tel:+923001234567">+92 300 1234567</a></div></div>
            <div className="contact-detail"><span className="contact-detail-icon">⌖</span><div><small>VISIT</small><span>Gulberg III, Lahore · Mon–Sat, 10 AM–6 PM</span></div></div>
          </div>
          <form className="inquiry-form" onSubmit={submitInquiry}>
            <div className="form-heading"><span className="form-kicker">ADMISSIONS TEAM</span><h3>Send an inquiry</h3><p>We’ll open a message in your email app.</p></div>
            <label>Your name<input name="name" required placeholder="e.g. Ayesha Khan" autoComplete="name" /></label>
            <label>Email address<input name="email" type="email" required placeholder="you@example.com" autoComplete="email" /></label>
            <label>I'm interested in<select name="course" value={selectedCourse} onChange={(event) => setSelectedCourse(event.target.value)}><option value="">Choose a course or question</option>{COURSES.map((course) => <option key={course.title} value={course.title}>{course.title}</option>)}<option value="Free demo class">Free demo class</option><option value="General admissions">General admissions</option></select></label>
            <label>Message<textarea name="message" rows="3" placeholder="Tell us what you would like to know…" /></label>
            <button className="button button-primary form-submit" type="submit">Continue to email <span>↗</span></button>
            {formSent && <p className="form-success" role="status">Your email app should open with the inquiry ready to send.</p>}
          </form>
        </section>
      </main>

      <footer className="site-footer"><a className="brand footer-brand" href="#home" onClick={() => navigateTo("home")}><span className="brand-mark">C</span><span>Cortex <b>AI Academy</b></span></a><p>Learn with curiosity. Build with intention.</p><div><a href="#courses" onClick={() => navigateTo("courses")}>Courses</a><a href={`${API}/admin`} target="_blank" rel="noreferrer">Admin Panel</a><a href="mailto:info@cortexaiacademy.pk">Email us</a></div><small>© {new Date().getFullYear()} Cortex AI Academy · Lahore, Pakistan</small></footer>

      {!open && <button className="launcher" onClick={() => setOpen(true)} aria-label="Open Cortex AI Academy chat"><span className="launcher-mark">C</span><span className="launcher-pulse" /></button>}

      {open && <div className="widget" aria-label="Cortex AI Academy chat">
        <div className="header">
          <div className="avatar">{status === "handoff" ? "H" : "C"}</div>
          <div className="htext"><strong>Cortex AI Support</strong><small><span className="dot" />{status === "handoff" ? "Human agent" : "AI assistant · Online"}</small></div>
          <button className="reset" onClick={resetChat} title="New chat" aria-label="New chat">↻</button>
          <button className="close" onClick={() => setOpen(false)} aria-label="Close chat">×</button>
        </div>
        {status === "handoff" && <div className="banner">Aap ek human agent se connected hain. Jawab ka intezar karein.</div>}
        <div className="messages">
          {messages.map((m, i) => <div key={i} className={`row ${m.role}`}><div className={`msg ${m.role}`} dir="auto">{m.role === "agent" && <span className="tag">Agent</span>}{m.text}{m.sources?.length > 0 && <span className="src">Source: {m.sources.join(", ")}</span>}</div><span className="time">{m.time}</span></div>)}
          {messages.length === 1 && !loading && <div className="chips">{SUGGESTIONS.map((suggestion) => <button key={suggestion} onClick={() => send(suggestion)}>{suggestion}</button>)}</div>}
          {loading && <div className="row bot"><div className="msg bot typing"><i /><i /><i /></div></div>}
          <div ref={endRef} />
        </div>
        <form className="composer" onSubmit={(event) => { event.preventDefault(); send(input); }}>
          <input value={input} onChange={(event) => setInput(event.target.value)} placeholder="Apna sawal likhein..." dir="auto" aria-label="Write a message" />
          <button type="submit" disabled={loading || !input.trim()} aria-label="Send message">↑</button>
        </form>
      </div>}
    </div>
  );
}
