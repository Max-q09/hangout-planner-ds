import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useApp } from "../lib/app.js";
import { shrink } from "../lib/media.js";
import { EMOJI } from "../lib/emoji.js";
import { explain } from "../lib/errors.js";
import { fileSize, minutes, preview } from "../lib/format.js";
import { Icon } from "./Icon.jsx";
import { MenuItem, Popover } from "./Popover.jsx";
import { Sheet } from "./Sheet.jsx";
import { SpotSheet, VoteSheet } from "./Pickers.jsx";

const MAX_FILE = 10 * 1024 * 1024;
// Browsers only allow the microphone on https or localhost.
const CAN_RECORD = typeof MediaRecorder !== "undefined" && Boolean(navigator.mediaDevices?.getUserMedia);

export function Composer({ chat, mode, clearMode, onSent, onHangout }) {
  const { api, store, notify, spotsById, session } = useApp();
  const [text, setText] = useState(() => store.drafts.get(chat.id) ?? "");
  const [menu, setMenu] = useState(null);
  const [emoji, setEmoji] = useState(null);
  const [sheet, setSheet] = useState(null);
  const [draft, setDraft] = useState(null); // a chosen photo or file, waiting for a caption
  const [recording, setRecording] = useState(false);
  const box = useRef();
  const photoInput = useRef();
  const fileInput = useRef();
  const lastTyped = useRef(0);
  const editing = mode?.type === "edit" ? mode.message : null;
  const reply = mode?.type === "reply" ? mode.message : null;
  const saved = useRef("");

  useEffect(() => {
    if (!mode) return;
    if (editing) {
      saved.current = text;
      setText(editing.text);
    }
    box.current?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode]);

  useEffect(() => {
    if (!editing) store.drafts.set(chat.id, text);
  }, [text, editing, store, chat.id]);

  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(140, el.scrollHeight + 3)}px`;
  }, [text, recording]);

  function type(value) {
    setText(value);
    if (!editing && value && Date.now() - lastTyped.current > 3000) {
      lastTyped.current = Date.now();
      api.typing(chat.id).catch(() => {});
    }
  }
  const cancelMode = () => {
    if (editing) setText(saved.current);
    clearMode();
  };

  function send(body, local) {
    const quoted = reply && {
      id: reply.id,
      senderId: reply.senderId,
      senderName: reply.senderName,
      text: reply.text,
      kind: reply.kind,
      deleted: false,
      spotId: reply.spotId,
    };
    store.send(chat.id, reply ? { ...body, replyTo: reply.id } : body, { replyTo: quoted, ...local });
    lastTyped.current = 0;
    clearMode();
    onSent();
  }

  async function submit(e) {
    e?.preventDefault();
    const body = text.trim();
    if (!body) return;
    if (editing) {
      try {
        if (body !== editing.text) store.upsert(await api.editMessage(chat.id, editing.id, body));
        cancelMode();
      } catch (err) {
        notify(explain(err));
      }
      return;
    }
    setText("");
    send({ text: body });
    box.current?.focus();
  }

  async function choose(file, asFile = false) {
    if (!file) return;
    if (!asFile && file.type.startsWith("image/") && file.type !== "image/gif") {
      try {
        const small = await shrink(file);
        return setDraft({ kind: "image", ...small, name: file.name, url: URL.createObjectURL(small.blob) });
      } catch {
        /* not a photo this browser can read, so send it as a file */
      }
    }
    if (file.size > MAX_FILE) return notify("Files can be up to 10 MB.");
    if (!file.size) return notify("That file is empty.");
    if (file.type === "image/gif") return setDraft({ kind: "image", blob: file, name: file.name, url: URL.createObjectURL(file) });
    setDraft({ kind: "file", blob: file, name: file.name });
  }
  function sendDraft(caption) {
    const { kind, blob, name, width, height, url } = draft;
    const fileName = name?.slice(0, 160) || (kind === "image" ? "Photo.jpg" : "File");
    const size = width ? { width, height } : {};
    send(
      { text: caption.trim(), fileName, ...size },
      { kind, blob, localUrl: url, media: { name: fileName, size: blob.size, ...size } },
    );
    setDraft(null);
  }

  const insert = (e) => {
    const el = box.current;
    const [a, b] = [el.selectionStart, el.selectionEnd];
    type(text.slice(0, a) + e + text.slice(b));
    requestAnimationFrame(() => el.setSelectionRange(a + e.length, a + e.length));
  };
  const above = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    return { x: r.left, y: r.top - 340 };
  };
  const pick = (fn) => () => {
    setMenu(null);
    fn();
  };

  return (
    <div className="composer">
      {(reply || editing) && (
        <div className="composer-mode">
          <Icon name={reply ? "reply" : "edit"} size={20} />
          <div>
            <b>{reply ? `Reply to ${reply.senderId === session.user.id ? "yourself" : reply.senderName}` : "Edit message"}</b>
            <span>{preview(reply ?? editing, spotsById)}</span>
          </div>
          <button className="icon-btn" onClick={cancelMode} aria-label="Cancel">
            <Icon name="close" size={20} />
          </button>
        </div>
      )}
      {recording ? (
        <Recorder
          onCancel={() => setRecording(false)}
          onDone={(blob, seconds) => {
            setRecording(false);
            send(
              { seconds, fileName: "Voice message" },
              { kind: "audio", blob, localUrl: URL.createObjectURL(blob), media: { seconds } },
            );
          }}
        />
      ) : (
        <form className="composer-row" onSubmit={submit}>
          {!editing && (
            <button type="button" className="icon-btn" aria-label="Attach" onClick={(e) => setMenu(above(e))}>
              <Icon name="plus" size={26} />
            </button>
          )}
          <div className="composer-box">
            <textarea
              ref={box}
              rows={1}
              value={text}
              maxLength={2000}
              placeholder="Message"
              aria-label="Message"
              onChange={(e) => type(e.target.value)}
              onKeyDown={(e) => {
                const keyboard = matchMedia("(hover: hover)").matches;
                if (e.key === "Enter" && !e.shiftKey && keyboard && !e.nativeEvent.isComposing) submit(e);
                if (e.key === "Escape" && mode) cancelMode();
              }}
              onPaste={(e) => {
                const file = [...e.clipboardData.files][0];
                if (file) {
                  e.preventDefault();
                  choose(file);
                }
              }}
            />
            <button type="button" className="icon-btn" aria-label="Emoji" onClick={(e) => setEmoji(above(e))}>
              <Icon name="smile" />
            </button>
          </div>
          {text.trim() || !CAN_RECORD || editing ? (
            <button className="btn primary round" disabled={!text.trim()} aria-label={editing ? "Save" : "Send"}>
              <Icon name={editing ? "check" : "send"} />
            </button>
          ) : (
            <button type="button" className="btn primary round" aria-label="Record a voice message" onClick={() => setRecording(true)}>
              <Icon name="mic" />
            </button>
          )}
        </form>
      )}

      <Popover at={menu} onClose={() => setMenu(null)} label="Attach">
        <MenuItem icon="route" onClick={pick(onHangout)}>
          Plan a hangout
        </MenuItem>
        <MenuItem icon="place" onClick={pick(() => setSheet("spot"))}>
          Share a place
        </MenuItem>
        <MenuItem icon="vote" onClick={pick(() => setSheet("vote"))}>
          Quick vote
        </MenuItem>
        <MenuItem icon="photo" onClick={pick(() => photoInput.current.click())}>
          Photo
        </MenuItem>
        <MenuItem icon="file" onClick={pick(() => fileInput.current.click())}>
          File
        </MenuItem>
      </Popover>
      <Popover at={emoji} onClose={() => setEmoji(null)} label="Emoji">
        <EmojiGrid onPick={insert} />
      </Popover>
      <input ref={photoInput} type="file" accept="image/*" hidden onChange={(e) => (choose(e.target.files[0]), (e.target.value = ""))} />
      <input ref={fileInput} type="file" hidden onChange={(e) => (choose(e.target.files[0], true), (e.target.value = ""))} />

      <SpotSheet
        open={sheet === "spot"}
        onClose={() => setSheet(null)}
        onPick={(spotId) => {
          setSheet(null);
          send({ spotId }, { kind: "spot", spotId });
        }}
      />
      <VoteSheet
        open={sheet === "vote"}
        onClose={() => setSheet(null)}
        onSend={(question) => {
          setSheet(null);
          send({ question }, { kind: "poll", question });
        }}
      />
      <DraftSheet draft={draft} onClose={() => setDraft(null)} onSend={sendDraft} />
    </div>
  );
}

export function EmojiGrid({ onPick }) {
  return (
    <div className="emoji-grid">
      {EMOJI.map(([name, list]) => (
        <section key={name}>
          <h3>{name}</h3>
          <div>
            {list.map((e) => (
              <button type="button" key={e} onClick={() => onPick(e)}>
                {e}
              </button>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

function DraftSheet({ draft, onClose, onSend }) {
  const [caption, setCaption] = useState("");
  useEffect(() => setCaption(""), [draft]);
  return (
    <Sheet open={Boolean(draft)} onClose={onClose} title={draft?.kind === "file" ? "Send a file" : "Send a photo"}>
      <form
        className="sheet-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (draft) onSend(caption);
        }}
      >
        {draft?.kind === "image" && <img className="draft-photo" src={draft.url} alt="Your photo" />}
        {draft?.kind === "file" && (
          <div className="file-card still">
            <Icon name="file" size={26} />
            <span>
              <strong>{draft.name}</strong>
              <small>{fileSize(draft.blob.size)}</small>
            </span>
          </div>
        )}
        <input value={caption} onChange={(e) => setCaption(e.target.value)} placeholder="Add a caption" aria-label="Caption" maxLength={2000} />
        <button className="btn primary wide">Send</button>
      </form>
    </Sheet>
  );
}

function Recorder({ onCancel, onDone }) {
  const { notify } = useApp();
  const [seconds, setSeconds] = useState(0);
  const rec = useRef(null);
  const keep = useRef(false);
  const cb = useRef({ onCancel, onDone });
  cb.current = { onCancel, onDone };

  useEffect(() => {
    let stream;
    let timer;
    let gone = false;
    const started = { at: 0 };
    navigator.mediaDevices.getUserMedia({ audio: true }).then(
      (s) => {
        stream = s;
        if (gone) return s.getTracks().forEach((t) => t.stop());
        const chunks = [];
        const r = new MediaRecorder(s);
        rec.current = r;
        r.ondataavailable = (e) => chunks.push(e.data);
        r.onstop = () => {
          s.getTracks().forEach((t) => t.stop());
          const length = Math.round((Date.now() - started.at) / 1000);
          if (keep.current && chunks.length) cb.current.onDone(new Blob(chunks, { type: r.mimeType }), Math.max(1, length));
        };
        started.at = Date.now();
        r.start();
        timer = setInterval(() => {
          const n = Math.floor((Date.now() - started.at) / 1000);
          setSeconds(n);
          if (n >= 300) finish();
        }, 250);
      },
      () => {
        if (gone) return;
        notify("Allow the microphone to record a voice message.");
        cb.current.onCancel();
      },
    );
    return () => {
      gone = true;
      clearInterval(timer);
      if (rec.current?.state === "recording") rec.current.stop();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function finish() {
    keep.current = true;
    if (rec.current?.state === "recording") rec.current.stop();
  }
  return (
    <div className="composer-row recording" role="status">
      <button className="icon-btn" onClick={onCancel} aria-label="Delete recording">
        <Icon name="trash" />
      </button>
      <span className="rec-dot" />
      <span className="grow">Recording {minutes(seconds)}</span>
      <button className="btn primary round" onClick={finish} aria-label="Send voice message">
        <Icon name="send" />
      </button>
    </div>
  );
}
