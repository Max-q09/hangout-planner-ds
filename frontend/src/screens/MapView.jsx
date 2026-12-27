import { useApp } from "../lib/app.js";
import { go } from "../lib/router.js";
import { lineColour, rupees } from "../lib/format.js";
import { useLoad } from "../lib/useLoad.js";
import { span } from "../lib/format.js";
import { Screen } from "../components/Screen.jsx";
import { ItineraryMap } from "../components/ItineraryMap.jsx";
import { CityMap } from "../components/CityMap.jsx";
import { Empty, Gate } from "../components/States.jsx";
import { usePlan } from "./Results.jsx";

export default function MapView({ pid, spot }) {
  const plan = usePlan(pid);
  const { api, map, session, spotsById } = useApp();
  // The itinerary may not exist (no feasible plan), so a failure here only hides its tab.
  const itinerary = useLoad(() => api.itinerary(pid), [api, pid]);
  const stops = itinerary.data?.stops ?? [];
  const showPlan = stops.length > 0 && spot == null;
  return (
    <Screen back={`/p/${pid}/results`} title="Routes" sub={plan.data?.group.name}>
      <Gate load={plan} label="Loading routes">
        {({ results, ids, nameOf }) => (
          <Gate load={map} label="Loading the map">
            {(city) => {
              const recs = results.recommendations;
              if (!recs.length) return <Empty title="No spot to show">This poll has no recommended spots.</Empty>;
              const chosen = recs.find((r) => String(r.spotId) === spot) ?? recs[0];
              const plain = (id) => spotsById.get(id)?.name ?? `Spot ${id}`;
              const trips = Object.entries(chosen.perUser).sort((a, b) => ids.indexOf(a[0]) - ids.indexOf(b[0]));
              const mins = trips.map(([, t]) => t.minutes);
              return (
                <>
                  <div className="segmented" role="tablist" aria-label="Spots">
                    {stops.length > 0 && (
                      <button
                        role="tab"
                        aria-selected={showPlan}
                        className={showPlan ? "on" : ""}
                        onClick={() => go(`/p/${pid}/map`, { replace: true })}
                      >
                        Itinerary
                      </button>
                    )}
                    {recs.map((r) => (
                      <button
                        key={r.spotId}
                        role="tab"
                        aria-selected={!showPlan && r === chosen}
                        className={!showPlan && r === chosen ? "on" : ""}
                        onClick={() => go(`/p/${pid}/map?spot=${r.spotId}`, { replace: true })}
                      >
                        <b>{r.rank}</b> {r.spot?.name ?? `Spot ${r.spotId}`}
                      </button>
                    ))}
                  </div>

                  {showPlan ? (
                    <>
                      <div className="map-tall" key="plan">
                        <ItineraryMap stops={stops} ids={ids} />
                      </div>
                      <ol className="plan-list">
                        {stops.map((s, i) => (
                          <li key={s.spotId}>
                            <span className="stop-no">{i + 1}</span>
                            <strong>{plain(s.spotId)}</strong>
                            <span className="num muted">{span(s.startSlot, s.endSlot)}</span>
                          </li>
                        ))}
                      </ol>
                      <p className="map-caption">
                        Your route to the first stop is in your colour. The dark lines join the stops in order.
                      </p>
                    </>
                  ) : (
                    <>
                  <div className="map-frame tall" key={chosen.spotId}>
                    <CityMap
                      map={city}
                      spotNode={chosen.spot?.nodeId}
                      routes={trips.map(([uid, t]) => ({ id: uid, path: t.path, colour: lineColour(uid, ids) }))}
                      homes={trips.map(([uid, t]) => ({ id: uid, nodeId: t.path[0], colour: lineColour(uid, ids) }))}
                    />
                  </div>

                  <p className="map-caption">
                    <strong>{chosen.spot?.name}</strong>
                    {chosen.spot?.area ? ` in ${chosen.spot.area}. ` : ". "}
                    Longest trip {Math.max(...mins)} min, shortest {Math.min(...mins)} min.
                  </p>

                  <ul className="legend">
                    {trips.map(([uid, t]) => (
                      <li key={uid}>
                        <i style={{ background: lineColour(uid, ids) }} />
                        <span>{uid === session.user.id ? "You" : nameOf(uid)}</span>
                        <span className="num">{t.minutes} min</span>
                        <span className="num muted">{t.costRs ? `${rupees(t.costRs)} fare` : "No fare"}</span>
                      </li>
                    ))}
                  </ul>
                    </>
                  )}
                </>
              );
            }}
          </Gate>
        )}
      </Gate>
    </Screen>
  );
}
