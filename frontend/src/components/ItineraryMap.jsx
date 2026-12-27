import { useApp } from "../lib/app.js";
import { useRoutes } from "../lib/useRoutes.js";
import { lineColour } from "../lib/format.js";
import { CityMap } from "./CityMap.jsx";
import { Gate } from "./States.jsx";

// Every stop of the plan on the city map, numbered in visiting order, with the route
// between each pair of stops. The signed-in user's own trip to the first stop is drawn in their colour.
export function ItineraryMap({ stops, ids }) {
  const { map, session, spotsById } = useApp();
  const nodes = stops.map((s) => spotsById.get(s.spotId)?.nodeId);
  const home = session.user.homeNodeId;
  const pairs = [];
  if (home != null && nodes[0] != null) pairs.push([home, nodes[0]]);
  for (let i = 1; i < nodes.length; i++) pairs.push([nodes[i - 1], nodes[i]]);
  const route = useRoutes(pairs);

  return (
    <Gate load={map} label="Loading the map">
      {(city) => {
        const mine = home != null && nodes[0] != null ? route(home, nodes[0]) : null;
        const legs = [];
        for (let i = 1; i < nodes.length; i++) {
          const r = route(nodes[i - 1], nodes[i]);
          if (r) legs.push({ id: `${stops[i - 1].spotId}-${stops[i].spotId}`, path: r.path, colour: "var(--ink)", leg: true });
        }
        return (
          <div className="map-frame">
            <CityMap
              map={city}
              routes={[
                ...(mine ? [{ id: "me", path: mine.path, colour: lineColour(session.user.id, ids ?? [session.user.id]) }] : []),
                ...legs,
              ]}
              homes={home != null ? [{ id: "me", nodeId: home, colour: lineColour(session.user.id, ids ?? [session.user.id]) }] : []}
              stops={stops.flatMap((s, i) => (nodes[i] == null ? [] : [{ id: s.spotId, nodeId: nodes[i], n: i + 1 }]))}
            />
          </div>
        );
      }}
    </Gate>
  );
}
