import { useRef } from "react";
import { mediaUrl } from "./api.js";

// Profile silhouette drawn from simple shapes, so the card already looks right before you upload anything.
// Eye position in this drawing is about (122, 92) in a 200x260 box; the glowing dot is placed there.
function Profile() {
  return (
    <svg viewBox="0 0 200 260" aria-hidden="true">
      <defs>
        <filter id="fc-soft" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="3.4" /></filter>
      </defs>
      <g fill="#070403" filter="url(#fc-soft)">
        <path d="M-40 520 L-40 232 C-40 205 30 196 78 188 L124 188 C170 196 240 205 240 232 L240 520 Z" />
        <path d="M82 140 L82 196 L126 196 L120 140 Z" />
        <ellipse cx="100" cy="98" rx="40" ry="50" />
        <ellipse cx="118" cy="128" rx="25" ry="22" />
        <path d="M134 92 L160 110 L137 118 Z" />
        <circle cx="140" cy="126" r="6" />
        <circle cx="72" cy="64" r="19" /><circle cx="90" cy="52" r="21" /><circle cx="111" cy="47" r="20" />
        <circle cx="129" cy="55" r="17" /><circle cx="62" cy="88" r="15" /><circle cx="58" cy="110" r="13" />
        <circle cx="140" cy="68" r="12" />
      </g>
    </svg>
  );
}

// The "What's the point of the frame?" card. Pass a portrait URL as `src`, or leave it empty for the placeholder.
export default function FrameCard({ src = "" }) {
  const ref = useRef(null);
  const cut = /\.png(\?|$)/i.test(src); // a PNG is treated as a transparent cutout, anything else as a normal photo

  const move = (e) => {
    const r = ref.current.getBoundingClientRect();
    ref.current.style.setProperty("--dx", ((e.clientX - r.left) / r.width - 0.5) * 20 + "px");
    ref.current.style.setProperty("--dy", ((e.clientY - r.top) / r.height - 0.5) * 20 + "px");
  };
  const leave = () => { ref.current.style.setProperty("--dx", "0px"); ref.current.style.setProperty("--dy", "0px"); };

  return (
    <div className="bc fc" data-rv="1" ref={ref} onPointerMove={move} onPointerLeave={leave}>
      {src
        ? <img className={"fc-img" + (cut ? " cut" : "")} src={mediaUrl(src)} alt="" aria-hidden="true" />
        : <div className="fc-sil" aria-hidden="true"><Profile /></div>}
      <div className={"fc-vf" + (src ? "" : " ph")} aria-hidden="true" />
      <q>What's the point of the frame?</q>
    </div>
  );
}
