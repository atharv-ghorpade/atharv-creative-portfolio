import { useEffect } from "react";

// Hero collage layout: [x, y, rotation, width, height] in "u" units (1u is about 1% of the screen).
export const L = [[0,-1,0,17,21],[-15,3,-6,13,16],[15,2,5,13,16],[-8,12,-3,12,14],[9,13,6,11,13],[-22,-9,-10,9,11],[22,-10,9,9,11]];

const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const ease = (t) => 1 - Math.pow(1 - t, 3);

// Drives every scroll-linked effect: the hero pile, the work stream, the service panels and the blur-in reveals.
export function useChoreography(ready) {
  useEffect(() => {
    if (!ready) return;
    const q = (s) => document.querySelector(s), qa = (s) => [...document.querySelectorAll(s)];
    const hero = q(".hero"), work = q(".work"), track = q("#track"), wt = q("#wt"), hc = q("#hc"),
      hint = q("#hint"), svc = q("#services");
    const pcs = qa(".pc"), wks = qa(".wk"), pans = qa(".pn"), rvs = qa("[data-rv]");
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches, t0 = performance.now();
    let vh, vw, u, xs, raf;
    const workEnd = () => {
      const last = wks[wks.length - 1];
      return last ? Math.max(0, last.offsetLeft + last.offsetWidth / 2 - vw / 2) : 0;
    };

    const size = () => {
      vh = innerHeight; vw = innerWidth;
      u = vw < 700 ? Math.min(vw / 36, vh / 58) : Math.min(vw, vh * 1.5) / 78;
      xs = vw < 700 ? 0.72 : 1;
      pcs.forEach((c, i) => {
        const [rw, rh] = c.dataset.ratio.split("/").map(Number);
        const width = L[i][3] * u;
        c.style.width = width + "px";
        c.style.height = width * rh / rw + "px";
      });
      work.style.height = `${vh + workEnd()}px`;
    };
    const prog = (s) => { const r = s.getBoundingClientRect(); return clamp(-r.top / (r.height - vh)); };

    const frame = (now) => {
      const p = prog(hero), fly = clamp(p / 0.4);
      pcs.forEach((c, i) => {
        const l = L[i], t = reduce ? 1 : ease(clamp((now - t0 - 300 - i * 130) / 1500)), sp = 1 + fly * 3.4;
        c.style.transform = `translate(-50%,-50%) translate(${l[0] * u * xs * t * sp}px,${l[1] * u * t * sp}px) rotate(${l[2] * t * (1 + fly * 0.6)}deg) scale(${(0.55 + 0.45 * t) * (1 + fly * 1.6)})`;
        c.style.opacity = t * (1 - clamp((fly - 0.5) / 0.5));
        c.style.filter = fly > 0.02 ? `blur(${fly * 7}px)` : "none";
      });
      hc.style.opacity = clamp((p - 0.3) / 0.12);
      hc.classList.toggle("on", p > 0.34);
      hint.style.opacity = 1 - clamp(p * 10);

      const wp = prog(work), max = workEnd();
      track.style.transform = `translate3d(${-wp * max}px,-50%,0)`;
      wt.style.opacity = 1 - clamp((wp * max) / (vw * 0.45));
      wks.forEach((b) => {
        const r = b.getBoundingClientRect();
        if (r.right < -200 || r.left > vw + 200) return;
        const d = (r.left + r.width / 2 - vw / 2) / vw;
        b.style.transform = reduce ? "none" : `rotateY(${d * -16}deg) rotateZ(${d * -3}deg) scale(${1 - Math.min(Math.abs(d), 1) * 0.12})`;
      });

      const sp = clamp((vh - svc.getBoundingClientRect().top) / (vh * 0.9));
      pans.forEach((b, i) => b.style.setProperty("--ty", (1 - clamp(sp * 2.2 - i * 0.15)) * 320 + "px"));

      rvs.forEach((e) => {
        const qv = clamp((vh * 0.96 - e.getBoundingClientRect().top) / (vh * 0.3));
        e.style.opacity = qv;
        e.style.transform = qv < 1 ? `translateY(${(1 - qv) * 80}px)` : "";
        e.style.filter = qv < 1 ? `blur(${(1 - qv) * 12}px)` : "";
      });
      raf = requestAnimationFrame(frame);
    };

    size();
    addEventListener("resize", size);
    document.fonts?.ready.then(size);
    raf = requestAnimationFrame(frame);
    return () => { cancelAnimationFrame(raf); removeEventListener("resize", size); };
  }, [ready]);
}
