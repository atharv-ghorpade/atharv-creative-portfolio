import { createContext, useContext, useEffect, useState } from "react";
import { apiUrl } from "./api.js";

const Ctx = createContext(null);

const blank = {
  work: { t: "New project", d: "", type: "image", src: "", poster: "", ar: "4/5" },
  services: { n: "New service", d: "" },
  reviews: { n: "Client name", h: "@handle", t: "" },
};

const Text = ({ label, v, set, area, type = "text" }) => (
  <label>{label}{area
    ? <textarea rows={3} value={v} onChange={(e) => set(e.target.value)} />
    : <input type={type} value={v} onChange={(e) => set(e.target.value)} />}</label>
);

function Url({ label, v, set, accept = "image/*,video/*" }) {
  const { upload, say } = useContext(Ctx);
  return (
    <div className="f"><span>{label}</span>
      <div className="urlrow">
        <input value={v} placeholder="Upload a file, or paste /uploads/… or https://…" onChange={(e) => set(e.target.value, null)} />
        <label className="btn sm">Upload
          <input type="file" hidden accept={accept} onChange={async (e) => {
            const file = e.target.files[0]; if (!file) return;
            say(`Uploading ${file.name}…`);
            try { set(await upload(file), file.type); say("Uploaded. Remember to press Save."); }
            catch (er) { say(er.message, true); }
            e.target.value = "";
          }} />
        </label>
      </div>
    </div>
  
  );
}

// The /admin page: edit text, upload photos and videos, press Save. No code editing needed.
export default function Admin() {
  const [tok, setTok] = useState(localStorage.getItem("admin_token") || "");
  const [c, setC] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [msg, setMsg] = useState({ t: "", err: false });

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
  if (!c) return <div className="boot">{loadError && <p className="msg err" role="alert">Could not load admin content: {loadError}. Check the backend and reload.</p>}</div>;

  const edit = (fn) => setC((p) => { const n = structuredClone(p); fn(n); return n; });
  const say = (t, err = false) => setMsg({ t, err });

  const upload = async (file) => {
    const fd = new FormData(); fd.append("file", file);
    const r = await fetch(apiUrl("/api/admin/upload"), { method: "POST", headers: { "X-Admin-Token": tok }, body: fd });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "Upload failed");
    return (await r.json()).url;
  };
  const save = async () => {
    localStorage.setItem("admin_token", tok);
    say("Saving…");
    const r = await fetch(apiUrl("/api/admin/content"), {
      method: "PUT", headers: { "Content-Type": "application/json", "X-Admin-Token": tok }, body: JSON.stringify(c),
    });
    if (r.ok) say("Saved. Open the site and refresh to see it.");
    else say((await r.json().catch(() => ({}))).detail || "Could not save", true);
  };

  const listBtns = (key, i) => (
    <div className="urlrow">
      <button className="btn sm" onClick={() => edit((n) => { if (i > 0) [n[key][i - 1], n[key][i]] = [n[key][i], n[key][i - 1]]; })}>Move up</button>
      <button className="btn sm" onClick={() => edit((n) => n[key].splice(i, 1))}>Remove</button>
    </div>
  );

  return (
    <Ctx.Provider value={{ upload, say }}>
    <div className="adm">
      <h1>Admin</h1>
      <p className="sub">Change your content here. Nothing goes live until you press Save.</p>
      <Text label="Admin password (the ADMIN_TOKEN from backend/.env)" type="password" v={tok} set={setTok} />

      <fieldset><legend>Basics</legend>
        <div className="two">
          <Text label="Your name" v={c.name} set={(v) => edit((n) => { n.name = v; })} />
          <Text label="Contact email" v={c.email} set={(v) => edit((n) => { n.email = v; })} />
        </div>
        <div className="two">
          <Text label="Instagram link" v={c.social.ig} set={(v) => edit((n) => { n.social.ig = v; })} />
          <Text label="YouTube link" v={c.social.yt} set={(v) => edit((n) => { n.social.yt = v; })} />
        </div>
        <Text label="Vimeo link" v={c.social.vm} set={(v) => edit((n) => { n.social.vm = v; })} />
      </fieldset>

      <fieldset><legend>Hero collage (7 frames, the first is the centre card)</legend>
        {c.hero.map((h, i) => (
          <div className="two" key={i}>
            <Url label={`Frame ${i + 1}`} v={h} set={(v) => edit((n) => { n.hero[i] = v; })} />
            <label>Frame {i + 1} ratio
              <select value={c.hero_ar[i]} onChange={(e) => edit((n) => { n.hero_ar[i] = e.target.value; })}>
                <option value="4/5">Portrait (4/5)</option>
                <option value="16/10">Landscape (16/10)</option>
                <option value="9/16">Vertical (9/16)</option>
              </select>
            </label>
          </div>
        ))}
        <Url label="Headline pill (small rounded frame in the title)" v={c.pills[0]} set={(v) => edit((n) => { n.pills[0] = v; })} />
      </fieldset>

      <fieldset><legend>About</legend>
        <div className="two">
          <Url label="About portrait" v={c.about} set={(v) => edit((n) => { n.about = v; })} />
          <Url label="Red frame card portrait" accept="image/*" v={c.silhouette} set={(v) => edit((n) => { n.silhouette = v; })} />
        </div>
        <p style={{ margin: 0, fontSize: 12, color: "var(--muted)" }}>A photo with a plain light background, or a transparent PNG cutout. Do not upload a normal photo saved as PNG.</p>
      </fieldset>

      <fieldset><legend>Work</legend>
        {c.work.map((w, i) => (
          <div className="item" key={i}>
            <div className="two">
              <Text label="Title" v={w.t} set={(v) => edit((n) => { n.work[i].t = v; })} />
              <Text label="Short description" v={w.d} set={(v) => edit((n) => { n.work[i].d = v; })} />
            </div>
            <Url label="Photo or video file" v={w.src} set={(v, t) => edit((n) => { n.work[i].src = v; if (t) n.work[i].type = t.startsWith("video") ? "video" : "image"; })} />
            {w.type === "video" && <Url label="Video thumbnail (optional)" v={w.poster} set={(v) => edit((n) => { n.work[i].poster = v; })} />}
            <div className="two">
              <label>Type<select value={w.type} onChange={(e) => edit((n) => { n.work[i].type = e.target.value; })}><option>image</option><option>video</option></select></label>
              <label>Card shape<select value={w.ar} onChange={(e) => edit((n) => { n.work[i].ar = e.target.value; })}><option value="4/5">Portrait (4/5)</option><option value="16/10">Landscape (16/10)</option><option value="9/16">Vertical (9/16)</option></select></label>
            </div>
            {listBtns("work", i)}
          </div>
        ))}
        <button className="btn sm" onClick={() => edit((n) => n.work.push({ ...blank.work }))}>Add a work item</button>
      </fieldset>

      <fieldset><legend>Services</legend>
        {c.services.map((s, i) => (
          <div className="item" key={i}>
            <Text label="Name" v={s.n} set={(v) => edit((n) => { n.services[i].n = v; })} />
            <Text label="What's included" v={s.d} area set={(v) => edit((n) => { n.services[i].d = v; })} />
            {listBtns("services", i)}
          </div>
        ))}
        <button className="btn sm" onClick={() => edit((n) => n.services.push({ ...blank.services }))}>Add a service</button>
      </fieldset>

      <fieldset><legend>Client reviews</legend>
        {c.reviews.map((r, i) => (
          <div className="item" key={i}>
            <div className="two">
              <Text label="Client name" v={r.n} set={(v) => edit((n) => { n.reviews[i].n = v; })} />
              <Text label="Handle" v={r.h} set={(v) => edit((n) => { n.reviews[i].h = v; })} />
            </div>
            <Text label="Review" v={r.t} area set={(v) => edit((n) => { n.reviews[i].t = v; })} />
            {listBtns("reviews", i)}
          </div>
        ))}
        <button className="btn sm" onClick={() => edit((n) => n.reviews.push({ ...blank.reviews }))}>Add a review</button>
      </fieldset>

      <div className="bar">
        <span className={"msg" + (msg.err ? " err" : "")} role="status">{msg.t}</span>
        <button className="btn" style={{ background: "var(--ember)" }} onClick={save}>Save changes</button>
      </div>
    </div>
    </Ctx.Provider>
  );
}
