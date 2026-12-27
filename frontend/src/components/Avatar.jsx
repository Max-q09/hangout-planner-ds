import { useMedia } from "../lib/media.js";
import { lineColour, userColour } from "../lib/format.js";

// A person is their photo or initial. A group is its photo or its members' transit lines.
export function Avatar({ name = "", id, photoId, ids, size = 48, colour, online }) {
  const { url } = useMedia(photoId);
  const style = { "--size": `${size}px`, "--c": colour ?? (id ? userColour(id) : undefined) };
  return (
    <span className={`avatar ${ids && !url ? "group" : ""}`} style={style} aria-hidden="true">
      {url ? (
        <img src={url} alt="" />
      ) : ids ? (
        <span className="lines">
          {ids.slice(0, 5).map((u) => (
            <i key={u} style={{ background: lineColour(u, ids) }} />
          ))}
        </span>
      ) : (
        name.slice(0, 1).toUpperCase()
      )}
      {online && <i className="online" />}
    </span>
  );
}

export function ChatAvatar({ chat, size, showOnline }) {
  if (chat.kind === "direct") {
    const peer = chat.members.find((m) => m.id === chat.peerId);
    return <Avatar id={chat.peerId} name={chat.name} photoId={chat.photoId} size={size} online={showOnline && peer?.online} />;
  }
  return <Avatar ids={chat.memberIds} photoId={chat.photoId} size={size} />;
}
