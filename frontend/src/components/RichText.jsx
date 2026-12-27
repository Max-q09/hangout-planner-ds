// *bold*, _italic_, ~strike~, `code` and links, as in most chat apps. Builds React nodes,
// so nothing a person types is ever treated as HTML.
const RULES = [
  [/`([^`\n]+)`/, (t, k) => <code key={k}>{t}</code>, true],
  [/(https?:\/\/[^\s<>"']+[^\s<>"'.,!?;:)\]])/, (t, k) => (
    <a key={k} href={t} target="_blank" rel="noopener noreferrer">
      {t}
    </a>
  ), true],
  [/(?<![\w*])\*(\S(?:[^*\n]*\S)?)\*(?![\w*])/, (t, k) => <strong key={k}>{format(t)}</strong>],
  [/(?<![\w_])_(\S(?:[^_\n]*\S)?)_(?![\w_])/, (t, k) => <em key={k}>{format(t)}</em>],
  [/(?<![\w~])~(\S(?:[^~\n]*\S)?)~(?![\w~])/, (t, k) => <s key={k}>{format(t)}</s>],
];

export function format(text) {
  let best = null;
  for (const [re, make] of RULES) {
    const hit = re.exec(text);
    if (hit && (!best || hit.index < best.hit.index)) best = { hit, make };
  }
  if (!best) return text;
  const { hit, make } = best;
  const rest = text.slice(hit.index + hit[0].length);
  return [text.slice(0, hit.index), make(hit[1], hit.index), ...[format(rest)].flat().map((n, i) => (typeof n === "string" ? n : <span key={`r${i}`}>{n}</span>))];
}

// One to three emoji on their own are shown large.
export const onlyEmoji = (text) => /^(?:\p{Extended_Pictographic}(?:\uFE0F|\p{Emoji_Modifier}|\u200D\p{Extended_Pictographic})*\s*){1,3}$/u.test(text);

export const RichText = ({ text }) => <>{format(text)}</>;
