import { useEffect, useRef, useState } from "react";
import { useApp } from "../lib/app.js";
import { useChats } from "../lib/store.js";
import { useLoad } from "../lib/useLoad.js";
import { go } from "../lib/router.js";
import { explain } from "../lib/errors.js";
import { shrink, useMedia } from "../lib/media.js";
import { lastSeen, lineColour } from "../lib/format.js";
import { Avatar, ChatAvatar } from "../components/Avatar.jsx";
import { Icon } from "../components/Icon.jsx";
import { InviteForm } from "../components/Invites.jsx";
import { Toggle } from "../components/Pickers.jsx";
import { MenuItem, Popover } from "../components/Popover.jsx";
import { LAN_URLS, ONLINE, phoneUrl, Qr } from "../components/Qr.jsx";
import { Screen } from "../components/Screen.jsx";
import { Sheet } from "../components/Sheet.jsx";
import { Loading } from "../components/States.jsx";
import { PhotoViewer } from "./Chat.jsx";

export default function ChatInfo({ gid }) {
  const { store } = useApp();
  const { chats, loaded } = useChats(store);
  const chat = chats.get(gid);
  useEffect(() => {
    if (loaded && !chat) go("/chats", { replace: true });
  }, [loaded, chat]);
  if (!chat) return <Loading />;
  return (
    <Screen back={`/g/${gid}`} title={chat.kind === "direct" ? "Contact" : "Group"}>
      <Info chat={chat} />
    </Screen>
  );
}

export function PhotoButton({ onPhoto, children, label }) {
  const { api, notify } = useApp();
  const input = useRef();
  const [busy, setBusy] = useState(false);
  async function choose(file) {
    if (!file) return;
    setBusy(true);
    try {
      const { blob } = await shrink(file, 512, true);
      await onPhoto((await api.upload(blob)).id);
    } catch (e) {
      notify(e.status ? explain(e) : "That photo couldn't be used. Try a JPEG or PNG.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <button className="photo-button" onClick={() => input.current.click()} disabled={busy} aria-label={label}>
      {children}
      <i>
        <Icon name="camera" size={18} />
      </i>
      <input
        ref={input}
        type="file"
        accept="image/*"
        hidden
        onClick={(e) => e.stopPropagation()}
        onChange={(e) => (choose(e.target.files[0]), (e.target.value = ""))}
      />
    </button>
  );
}

function Info({ chat }) {
  const { api, session, notify, store } = useApp();
  const me = session.user.id;
  const direct = chat.kind === "direct";
  const admin = chat.adminIds.includes(me);
  const [sheet, setSheet] = useState(null);
  const [menu, setMenu] = useState(null);
  const [photo, setPhoto] = useState(null);
  const peer = direct && chat.members.find((m) => m.id === chat.peerId);
  const gallery = useLoad(() => api.gallery(chat.id), [api, chat.id, chat.lastMessage?.id]);
  const common = useLoad(() => api.commonGroups(chat.peerId), [api, chat.peerId], { enabled: direct });
  const photos = (gallery.data ?? []).filter((m) => m.kind === "image");

  async function run(fn, done) {
    setMenu(null);
    try {
      const next = await fn();
      if (next?.memberIds) store.receive({ type: "chat", chat: next });
      if (done) notify(done);
      return true;
    } catch (e) {
      notify(explain(e));
      return false;
    }
  }
  async function message(person) {
    await run(async () => {
      const { chat: open } = await api.ask(person.username);
      if (open) go(`/g/${open.id}`);
      else notify(`Invite sent to ${person.username}`);
      return open;
    });
  }

  return (
    <div className="info">
      <section className="info-head">
        {direct ? (
          <ChatAvatar chat={chat} size={112} />
        ) : (
          <PhotoButton label="Change the group photo" onPhoto={(photoId) => run(() => api.editGroup(chat.id, { photoId }), "Group photo changed")}>
            <ChatAvatar chat={chat} size={112} />
          </PhotoButton>
        )}
        <h2>{chat.name}</h2>
        {direct ? (
          <>
            <p className="muted">{lastSeen(peer)}</p>
            {peer.about && <p>{peer.about}</p>}
          </>
        ) : (
          <>
            {chat.description && <p className="description">{chat.description}</p>}
            <button className="link" onClick={() => setSheet("edit")}>
              Edit name and description
            </button>
          </>
        )}
      </section>

      {!direct && (
        <section>
          <h3>{chat.members.length === 1 ? "1 member" : `${chat.members.length} members`}</h3>
          <div className="row">
            <button className="btn ghost small grow" onClick={() => setSheet("add")}>
              <Icon name="people" size={18} /> Invite people
            </button>
            <button className="btn ghost small grow" onClick={() => setSheet("invite")}>
              <Icon name="qr" size={18} /> Invite link
            </button>
          </div>
          <ul className="people">
            {chat.members.map((m) => (
              <li key={m.id}>
                <button
                  className="person"
                  disabled={m.id === me}
                  onClick={(e) => {
                    const r = e.currentTarget.getBoundingClientRect();
                    setMenu({ person: m, at: { x: r.left + 60, y: r.bottom - 8 } });
                  }}
                >
                  <Avatar id={m.id} name={m.username} photoId={m.photoId} size={42} online={m.online} colour={lineColour(m.id, chat.memberIds)} />
                  <span>
                    <strong>{m.id === me ? "You" : m.username}</strong>
                    <small>{m.about || (m.id === me ? "" : lastSeen(m))}</small>
                  </span>
                  {chat.adminIds.includes(m.id) && <em className="tag">Admin</em>}
                </button>
              </li>
            ))}
            {(chat.invited ?? []).map((a) => (
              <li key={a.id} className="invited">
                <span>
                  <strong>{a.username}</strong> <small>Invited</small>
                </span>
                {a.fromId === me && (
                  <button className="link quiet" onClick={() => run(() => api.declineAsk(a.id), "Invite taken back")}>
                    Take back
                  </button>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {direct && common.data?.length > 0 && (
        <section>
          <h3>Groups you're both in</h3>
          <ul className="people">
            {common.data.map((g) => (
              <li key={g.id}>
                <button className="person" onClick={() => go(`/g/${g.id}`)}>
                  <Avatar ids={g.memberIds} photoId={g.photoId} size={42} />
                  <span>
                    <strong>{g.name}</strong>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {photos.length > 0 && (
        <section>
          <h3>Photos</h3>
          <div className="gallery">
            {photos.map((m) => (
              <Thumb key={m.id} m={m} onOpen={() => setPhoto(m)} />
            ))}
          </div>
        </section>
      )}

      <section className="switches">
        <Toggle on={chat.muted} onChange={(muted) => run(() => api.prefs(chat.id, { muted }))}>
          Mute notifications
        </Toggle>
        <Toggle on={chat.pinned} onChange={(pinned) => run(() => api.prefs(chat.id, { pinned }))}>
          Pin to the top
        </Toggle>
        <Toggle on={chat.archived} onChange={(archived) => run(() => api.prefs(chat.id, { archived }))}>
          Archive
        </Toggle>
      </section>

      <section className="info-end">
        <button className="btn ghost wide" onClick={() => setSheet("clear")}>
          Clear chat
        </button>
        {!direct && (
          <button className="btn danger wide" onClick={() => setSheet("leave")}>
            Leave group
          </button>
        )}
      </section>

      <Popover at={menu?.at} onClose={() => setMenu(null)} label="Member options">
        {menu && (
          <>
            <MenuItem icon="chat" onClick={() => message(menu.person)}>
              Message {menu.person.username}
            </MenuItem>
            {admin && (
              <>
                <MenuItem
                  icon="user"
                  onClick={() => run(() => api.setAdmin(chat.id, menu.person.id, !chat.adminIds.includes(menu.person.id)))}
                >
                  {chat.adminIds.includes(menu.person.id) ? "Remove as admin" : "Make admin"}
                </MenuItem>
                <MenuItem icon="logout" danger onClick={() => run(() => api.removeMember(chat.id, menu.person.id), `Removed ${menu.person.username}`)}>
                  Remove from group
                </MenuItem>
              </>
            )}
          </>
        )}
      </Popover>

      <EditGroup open={sheet === "edit"} chat={chat} onClose={() => setSheet(null)} run={run} />
      <Sheet open={sheet === "add"} onClose={() => setSheet(null)} title="Invite people">
        <div className="sheet-form">
          <InviteForm groupId={chat.id} hint="They join the group when they accept." />
        </div>
      </Sheet>
      <Invite open={sheet === "invite"} chat={chat} admin={admin} onClose={() => setSheet(null)} />
      <Sheet open={sheet === "clear"} onClose={() => setSheet(null)} title="Clear this chat?">
        <div className="sheet-form">
          <p className="muted">This removes the messages for you only. Everyone else keeps theirs.</p>
          <button className="btn danger wide" onClick={async () => (await run(() => api.clear(chat.id), "Chat cleared")) && setSheet(null)}>
            Clear chat
          </button>
        </div>
      </Sheet>
      <Sheet open={sheet === "leave"} onClose={() => setSheet(null)} title={`Leave ${chat.name}?`}>
        <div className="sheet-form">
          <p className="muted">You won't see new messages. Someone in the group has to invite you to come back.</p>
          <button className="btn danger wide" onClick={async () => (await run(() => api.leave(chat.id), `Left ${chat.name}`)) && go("/chats")}>
            Leave group
          </button>
        </div>
      </Sheet>
      {photo && <PhotoViewer m={photo} onClose={() => setPhoto(null)} />}
    </div>
  );
}

function Thumb({ m, onOpen }) {
  const { url } = useMedia(m.media.id);
  return (
    <button onClick={onOpen} aria-label={`Photo from ${m.senderName}`}>
      {url && <img src={url} alt="" />}
    </button>
  );
}

function EditGroup({ open, chat, onClose, run }) {
  const { api } = useApp();
  const [name, setName] = useState(chat.name);
  const [description, setDescription] = useState(chat.description);
  useEffect(() => {
    if (!open) return;
    setName(chat.name);
    setDescription(chat.description);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  return (
    <Sheet open={open} onClose={onClose} title="Edit group">
      <form
        className="sheet-form"
        onSubmit={async (e) => {
          e.preventDefault();
          if (await run(() => api.editGroup(chat.id, { name: name.trim(), description: description.trim() }))) onClose();
        }}
      >
        <label className="field">
          <span>Name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} />
        </label>
        <label className="field">
          <span>Description</span>
          <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={3} maxLength={500} />
        </label>
        <button className="btn primary wide" disabled={!name.trim()}>
          Save
        </button>
      </form>
    </Sheet>
  );
}

function Invite({ open, chat, admin, onClose }) {
  const { api, notify } = useApp();
  const [code, setCode] = useState(chat.invite);
  useEffect(() => {
    if (open && !code) api.invite(chat.id).then((r) => setCode(r.code), (e) => notify(explain(e)));
  }, [open, code, api, chat.id, notify]);
  const base = phoneUrl() ?? location.origin;
  const url = `${base}/#/join/${code}`;
  return (
    <Sheet open={open} onClose={onClose} title="Invite to the group">
      {code ? (
        <div className="phone-link">
          <Qr url={url} />
          <p>
            {ONLINE ? "Friends can scan this or open the link" : "Friends on the same Wi-Fi or hotspot can scan this"} to join {chat.name}.
          </p>
          <code>{url}</code>
          {LAN_URLS.length > 1 && base === LAN_URLS[0] && <p className="small-print">If it doesn't open, check that both phones use the laptop's network.</p>}
          {admin && (
            <button
              className="link"
              onClick={() => api.invite(chat.id, true).then((r) => (setCode(r.code), notify("The old link no longer works")), (e) => notify(explain(e)))}
            >
              Replace this link
            </button>
          )}
        </div>
      ) : (
        <Loading label="Making a link" />
      )}
    </Sheet>
  );
}
