import { useApp } from "../lib/app.js";
import { useChats } from "../lib/store.js";
import { go } from "../lib/router.js";
import { dayList, names, slotStart, todayIso } from "../lib/format.js";
import { Converge } from "../components/HangoutCard.jsx";
import { needsVote } from "../components/PlanVote.jsx";
import { Empty, ErrorNote, Loading } from "../components/States.jsx";

const REPLY = { going: "You're going", maybe: "You might go", no: "You can't go" };

export default function Hangouts() {
  const { session, store } = useApp();
  const { polls, chats, loaded, error } = useChats(store);
  const me = session.user.id;
  const today = todayIso();
  const all = [...polls.values()].filter((p) => chats.has(p.groupId)).sort((a, b) => Number(b.id.slice(1)) - Number(a.id.slice(1)));
  const open = all.filter((p) => p.status === "open");
  const planned = all.filter((p) => p.plan);
  const sections = [
    ["Needs your answer", open.filter((p) => !p.answeredIds.includes(me))],
    ["Needs your vote", all.filter((p) => needsVote(p, me))],
    ["Coming up", planned.filter((p) => p.date >= today).sort((a, b) => a.date.localeCompare(b.date))],
    ["Voting on a plan", all.filter((p) => p.voting && !needsVote(p, me))],
    ["Collecting answers", open.filter((p) => p.answeredIds.includes(me))],
    ["Past", planned.filter((p) => p.date < today).sort((a, b) => b.date.localeCompare(a.date))],
  ].filter(([, list]) => list.length);

  return (
    <div className="screen list-screen">
      <header className="bar">
        <div className="bar-title">
          <h1>Hangouts</h1>
        </div>
      </header>
      <main className="body flush">
        {!loaded && (error ? <ErrorNote error={error} retry={() => store.refresh()} /> : <Loading label="Loading hangouts" />)}
        {loaded && !sections.length && (
          <Empty title="Nothing planned yet">
            Open a chat and tap Plan. Everyone says when they're free, and the app finds a time and a place that's fair to reach.
          </Empty>
        )}
        {sections.map(([title, list]) => (
          <section key={title}>
            <h2 className="list-head">{title}</h2>
            <ul className="chat-list">
              {list.map((p) => (
                <Row key={p.id} poll={p} chat={chats.get(p.groupId)} me={me} />
              ))}
            </ul>
          </section>
        ))}
      </main>
    </div>
  );
}

function Row({ poll, chat, me }) {
  const { spotsById } = useApp();
  const first = poll.plan?.stops[0];
  const day = new Date(poll.date + "T00:00:00");
  const answered = poll.answeredIds.includes(me);
  const waiting = poll.pendingIds.map((id) => (id === me ? "you" : chat.members.find((m) => m.id === id)?.username)).filter(Boolean);
  const votes = Object.keys(poll.votes ?? {}).length;
  const to = first || poll.voting ? `/p/${poll.id}/results` : answered ? `/p/${poll.id}` : `/p/${poll.id}/answer`;
  return (
    <li>
      <button className="chat-row" onClick={() => go(to)}>
        {first ? (
          <span className="date-block">
            <b>{day.getDate()}</b>
            {day.toLocaleDateString("en-IN", { month: "short" })}
          </span>
        ) : (
          <Converge ids={[...poll.answeredIds, ...poll.pendingIds]} all={chat.memberIds} done={poll.answeredIds} />
        )}
        <span className="chat-text">
          <strong>{first ? (spotsById.get(first.spotId)?.name ?? "Hangout") : chat.name}</strong>
          <span>{first ? `${slotStart(first.startSlot)} with ${chat.name}` : dayList(poll.dates)}</span>
          <span>{first
              ? (REPLY[poll.rsvps[me]] ?? "Say if you're going")
              : poll.voting
                ? `${votes} of ${poll.voterIds.length} voted on ${poll.options.length} plans`
                : waiting.length ? `Waiting for ${names(waiting)}` : "Everyone has answered"}</span>
        </span>
      </button>
    </li>
  );
}
