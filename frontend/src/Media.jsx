// One place that renders a photo, a video, or a placeholder. Used by every slot on the site.
export const isVid = (src, type) => type === "video" || /\.(mp4|webm|mov)(\?|$)/i.test(src || "");

export function Media({ src, type, tone = 0, label = "" }) {
  if (!src) return <div className={`ph t${tone}`}>{label}</div>;
  if (isVid(src, type))
    return <div className="ph"><video src={src} muted loop autoPlay playsInline /></div>;
  return <div className="ph" style={{ backgroundImage: `url("${src}")` }} />;
}
