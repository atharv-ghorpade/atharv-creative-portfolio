import { useEffect, useRef, useState } from "react";
import { Media, isVid } from "./Media.jsx";
import { apiUrl, mediaUrl } from "./api.js";
import { L, useChoreography } from "./choreography.js";
import Admin from "./Admin.jsx";
import FrameCard from "./FrameCard.jsx";

const HERO_LABELS = ["Portrait", "Wedding", "Film", "Brand", "Edit", "Lifestyle", "Reel"];
const STRIP = ["Photography", "Videography", "Editing", "Retouching"];

export default function App() {
  return location.pathname.startsWith("/admin") ? <Admin /> : <Site />;
}

function Site() {
  const [c, setC] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [menu, setMenu] = useState(false);
  const [lb, setLb] = useState(null);
  const [hover, setHover] = useState(null);
  const [act, setAct] = useState(-1);

  useEffect(() => {
    let active = true;
    fetch(apiUrl("/api/content"))
      .then((r) => {
        if (!r.ok) throw new Error(`Content API returned ${r.status}`);
        return r.json();
      })
      .then((content) => { if (active) setC(content); })
      .catch((error) => { if (active) setLoadError(error.message); });
    return () => { active = false; };
  }, []);
  useEffect(() => { if (c) document.title = `${c.name}: Photography, Videography & Editing`; }, [c]);
  useChoreography(c);
  if (!c) return <div className="boot">{loadError && <p className="msg err" role="alert">Could not load the site: {loadError}. Check the backend and reload.</p>}</div>;

  const def = { n: "Services", d: "Photography, video and editing, shaped around your project." };
  const cur = hover || def;
  const bk = ["#c24a2d", "#d8a548", "#8c2d1c", "#e7d5bd"];

  return (
    <>
      <nav>
        <a className="logo" href="#top">{c.name}</a>
        <div><a href="#contact">Book a shoot</a>
          <button onClick={() => setMenu(!menu)} aria-expanded={menu}>{menu ? "Close" : "Menu"}</button></div>
      </nav>
      <div id="menu" className={menu ? "on" : ""} onClick={(e) => e.target.tagName === "A" && setMenu(false)}>
        <a href="#top">Home</a><a href="#about">About</a><a href="#work">Work</a><a href="#services">Services</a><a href="#contact">Contact</a>
      </div>

      <header className="scene hero" id="top"><div className="stick">
        <div id="pile">
          {L.map((_, i) => (
            <div className="pc glass" key={i} data-ratio={c.hero_ar[i]} style={{ zIndex: i ? 1 : 3 }}>
              <Media src={c.hero[i]} tone={i % 5} label={HERO_LABELS[i]} />
            </div>
          ))}
        </div>
        <div className="hero-copy" id="hc">
          <h1 className="hl">
            <span className="ln"><span>Stories</span> <span className="pl"><Media src={c.pills[0]} tone={1} /></span> <span>told in</span></span>
            <span className="ln"><span>light &amp; motion,</span></span>
            <span className="ln it"><span>made to be felt.</span></span>
          </h1>
          <p>I'm {c.name}, a freelance photographer, videographer and editor. I shoot portraits, weddings and brand films, then edit them myself so everything feels like one voice.</p>
          <a className="btn" href="#work">See my work</a>
          <div className="strip"><div>{Array.from({ length: 16 }, (_, i) => <span key={i}>{STRIP[i % 4]}</span>)}</div></div>
        </div>
        <div className="hint" id="hint">Scroll to begin</div>
      </div></header>

      <section className="pad about" id="about"><div className="wrap">
        <h2 data-rv="1">(Hello, I'm {c.name})</h2>
        <div className="bento">
          <div className="bc" data-rv="1">
            <q>The best frame is usually the one right after the pose.</q>
            <Dots />
            <span style={{ font: "400 24px var(--serif)" }}>#Fact</span>
          </div>
          <div className="bc bphoto" data-rv="1">
            <div className="pic"><Media src={c.about} tone={3} label="Your portrait" /></div>
            <dl>
              <dt>Booking</dt><dt>Reply</dt><dd>Mon to Sat</dd><dd>Within 48 hours</dd>
              <dt style={{ gridColumn: "1/-1", marginTop: 6 }}>Location</dt>
              <dd style={{ gridColumn: "1/-1" }}>Your city, or anywhere with good light</dd>
            </dl>
          </div>
          <FrameCard src={c.silhouette} />
        </div>
      </div></section>

      <section className="scene work" id="work"><div className="stick">
        <div className="wtitle" id="wt"><span>#My-Work</span><small>A few frames and edits I'm proud of</small></div>
        <div className="track" id="track">
          {c.work.map((w, i) => {
            const [a, b] = w.ar.split("/").map(Number);
            return (
              <button key={i} className="wk" style={{ "--ar": w.ar, "--k": a / (b || 1), "--bk": bk[i % 4] }}
                onClick={() => w.src && setLb(w)}>
                <div className="im"><Media src={w.poster || (isVid(w.src, w.type) ? "" : w.src)} tone={i % 5} /></div>
                {isVid(w.src, w.type) || (!w.src && w.type === "video") ? <span className="play" /> : null}
                <div className="meta"><b>{w.t}</b><span>{w.d}{w.src ? "" : " · placeholder"}</span></div>
              </button>
            );
          })}
        </div>
      </div></section>

      <section className="svc" id="services">
        <small>Choose a service to see what's included</small>
        <h2 id="sh" key={cur.n}>{cur.n}</h2>
        <p id="sd">{cur.d}</p>
        <div className="panels" id="panels" onMouseLeave={() => setHover(null)}>
          {c.services.map((s, i) => (
            <button key={i} className={"pn" + (act === i ? " act" : "")}
              onMouseEnter={() => setHover(s)} onFocus={() => setHover(s)}
              onClick={() => { setAct(i); setHover(s); }}>
              <span>{s.n}</span>
            </button>
          ))}
        </div>
      </section>

      <section className="pad rev"><div className="wrap">
        <h2 data-rv="1">Don't believe me?</h2>
        <p className="sub" data-rv="1">Ask the people I've worked with.</p>
        <div className="rc3">{c.reviews.map((r, i) => <Review key={i} r={r} />)}</div>
      </div></section>

      <section className="pad glow" id="contact"><div className="wrap">
        <h2 data-rv="1">Let's make something</h2>
        <p style={{ color: "var(--muted)", margin: "0 0 34px", maxWidth: 480 }}>Tell me about your shoot, film or edit. I reply within 48 hours with availability and a quote.</p>
        <ContactForm services={c.services} email={c.email} />
      </div></section>

      <footer><div className="wrap">
        <span>© {new Date().getFullYear()} {c.name}</span>
        <div className="footer-links">
          <a href={`mailto:${c.email}`}>{c.email}</a>
          <a href="tel:8169770257">8169770257</a>
          <a href={c.social.ig}>Instagram</a>
          <a href={c.social.yt}>YouTube</a>
        </div>
      </div></footer>

      <Lightbox item={lb} onClose={() => setLb(null)} />
    </>
  );
}

// Dot grid card: dots light up under the pointer and fade out.
function Dots() {
  const flash = (e) => { const t = e.currentTarget; t.classList.add("on"); setTimeout(() => t.classList.remove("on"), 60); };
  return (
    <div className="dots">
      {Array.from({ length: 6 }, (_, r) => (
        <div key={r}>{Array.from({ length: r + 2 }, (_, k) => <i key={k} onPointerEnter={flash} />)}</div>
      ))}
    </div>
  );
}

function Review({ r }) {
  const [on, setOn] = useState(false);
  return (
    <div className="rv" data-rv="1">
      <div className="who"><div className="av" /><div><b>{r.n}</b><small>{r.h}</small></div></div>
      <p>{r.t}</p>
      <button className="like" aria-pressed={on} onClick={() => setOn(!on)}>{on ? "Liked" : "Like"}</button>
    </div>
  );
}

function ContactForm({ services, email }) {
  const [state, setState] = useState({ s: "idle", m: "" });
  const submit = async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    setState({ s: "sending", m: "" });
    try {
      const r = await fetch(apiUrl("/api/contact"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: f.get("n"), email: f.get("e"), phone: f.get("phone"),
          reference_url: f.get("reference") || null,
          service: f.get("s"), message: f.get("m"),
        }),
      });
      const result = await r.json();
      if (!r.ok) throw new Error(result.detail || "failed");
      e.target.reset();
      const message = result.email_notification === "sent"
        ? "Sent. I'll reply within 48 hours."
        : result.email_notification === "failed"
          ? `Your inquiry was saved, but the email notification failed. Please email me directly at ${email}.`
          : "Your inquiry was saved. Email notifications are not configured.";
      setState({ s: "ok", m: message });
    } catch {
      setState({ s: "err", m: `That didn't send. Please email me directly at ${email}.` });
    }
  };
  return (
    <form onSubmit={submit}>
      <label>Your name<input name="n" required maxLength={100} autoComplete="name" /></label>
      <label>Email<input name="e" type="email" required autoComplete="email" /></label>
      <label>Phone or WhatsApp (optional)<input name="phone" type="tel" maxLength={40} autoComplete="tel" /></label>
      <label>Inspiration reference link (optional)<input name="reference" type="url" maxLength={2048} placeholder="https://" /></label>
      <label>What do you need?<select name="s">{services.map((s) => <option key={s.n}>{s.n}</option>)}</select></label>
      <label>Tell me about the project<textarea name="m" rows={4} required minLength={5} maxLength={5000} /></label>
      <button className="btn" type="submit" disabled={state.s === "sending"} style={{ justifySelf: "start", background: "var(--ember)" }}>
        {state.s === "sending" ? "Sending…" : "Send enquiry"}
      </button>
      <div className={"msg" + (state.s === "err" ? " err" : "")} role="status">{state.m}</div>
    </form>
  );
}

function Lightbox({ item, onClose }) {
  const ref = useRef();
  useEffect(() => { item ? ref.current.showModal() : ref.current.close(); }, [item]);
  return (
    <dialog id="lb" ref={ref} onClick={(e) => e.target === ref.current && onClose()} onCancel={onClose}>
      <div className="in">
        <button className="btn x" onClick={onClose}>Close</button>
        <div className="view">
          {item && (isVid(item.src, item.type)
            ? <video src={mediaUrl(item.src)} poster={item.poster ? mediaUrl(item.poster) : undefined} controls muted loop autoPlay playsInline preload="metadata" />
            : <img src={mediaUrl(item.src)} alt={item.t} />)}
        </div>
        <div id="cap">{item && `${item.t}: ${item.d}`}</div>
      </div>
    </dialog>
  );
}
