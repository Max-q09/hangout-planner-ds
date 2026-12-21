import { useApp } from "../App.jsx";
import { go } from "../lib/router.js";
import { lineColour, rupees } from "../lib/format.js";
import { Screen } from "../components/Screen.jsx";
import { CityMap } from "../components/CityMap.jsx";
import { Empty, Gate } from "../components/States.jsx";
import { usePlan } from "./Results.jsx";

export default function MapView({ pid, spot }) {
  const plan = usePlan(pid);
  const { map, session } = useApp();
  return (
    <Screen back={`/p/${pid}/results`} title="Routes" sub={plan.data?.group.name}>
      <Gate load={plan} label="Loading routes">
        {({ results, ids, nameOf }) => (
          <Gate load={map} label="Loading the map">
            {(city) => {
              const recs = results.recommendations;
              if (!recs.length) return <Empty title="No spot to show">This poll has no recommended spots.</Empty>;
              const chosen = recs.find((r) => String(r.spotId) === spot) ?? recs[0];
              const trips = Object.entries(chosen.perUser).sort((a, b) => ids.indexOf(a[0]) - ids.indexOf(b[0]));
              const mins = trips.map(([, t]) => t.minutes);
              return (
                <>
                  <div className="segmented" role="tablist" aria-label="Spots">
                    {recs.map((r) => (
                      <button
                        key={r.spotId}
                        role="tab"
                        aria-selected={r === chosen}
                        className={r === chosen ? "on" : ""}
                        onClick={() => go(`/p/${pid}/map?spot=${r.spotId}`, { replace: true })}
                      >
                        <b>{r.rank}</b> {r.spot?.name ?? `Spot ${r.spotId}`}
                      </button>
                    ))}
                  </div>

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
              );
            }}
          </Gate>
        )}
      </Gate>
    </Screen>
  );
}
