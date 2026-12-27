import { useMemo } from "react";

const PAD = 5;

// The synthetic city drawn from /map node coordinates. Streets stay quiet so the
// member routes, drawn as transit lines, carry the picture.
export function CityMap({
  map,
  pick,
  selected,
  onPick,
  routes = [],
  homes = [],
  spotNode,
  stops = [],
  labels = true,
  className = "",
}) {
  const geo = useMemo(() => {
    const byId = new Map(map.nodes.map((n) => [n.id, n]));
    const xs = map.nodes.map((n) => n.x);
    const ys = map.nodes.map((n) => n.y);
    const box = [Math.min(...xs) - PAD, Math.min(...ys) - PAD, Math.max(...xs) - Math.min(...xs) + PAD * 2, Math.max(...ys) - Math.min(...ys) + PAD * 2];
    const areas = new Map();
    for (const n of map.nodes) {
      if (!n.area) continue;
      const a = areas.get(n.area) ?? { x: 0, y: 0, k: 0 };
      a.x += n.x;
      a.y += n.y;
      a.k += 1;
      areas.set(n.area, a);
    }
    const areaLabels = [...areas].map(([name, a]) => ({ name, x: a.x / a.k, y: a.y / a.k }));
    const order = { walk: 0, bus: 1, metro: 2 };
    const edges = [...map.edges].sort((a, b) => order[a.mode] - order[b.mode]);
    return { byId, box, areaLabels, edges };
  }, [map]);

  const pt = (id) => geo.byId.get(id);
  const line = (path) =>
    path
      .map((id) => pt(id))
      .filter(Boolean)
      .map((n) => `${n.x},${n.y}`)
      .join(" ");
  const spot = spotNode != null ? pt(spotNode) : null;

  return (
    <svg className={`city ${className}`} viewBox={geo.box.join(" ")} role={pick ? "group" : "img"} aria-label="City map">
      <g className="streets">
        {geo.edges.map((e, i) => {
          const a = pt(e.from);
          const b = pt(e.to);
          return <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} className={e.mode} />;
        })}
      </g>
      {labels &&
        geo.areaLabels.map((a) => (
          <text key={a.name} x={a.x} y={a.y} className="area">
            {a.name}
          </text>
        ))}

      {routes.map((r, i) => (
        <g key={r.id} className={`route ${r.leg ? "leg" : ""}`} style={{ "--i": i }}>
          <polyline points={line(r.path)} className="casing" pathLength="1" />
          <polyline points={line(r.path)} className="stroke" style={{ stroke: r.colour }} pathLength="1" />
        </g>
      ))}

      {homes.map((h) => {
        const n = pt(h.nodeId);
        return n ? <circle key={h.id} cx={n.x} cy={n.y} r="2.1" fill={h.colour} className="home-dot" /> : null;
      })}

      {spot && (
        <g className="spot-pin" style={{ "--n": routes.length }}>
          <circle cx={spot.x} cy={spot.y} r="3.4" />
          <circle cx={spot.x} cy={spot.y} r="1.3" className="core" />
        </g>
      )}

      {stops.map((s, i) => {
        const n = pt(s.nodeId);
        return n ? (
          <g key={s.id} className="stop-pin" style={{ "--n": routes.length + i }}>
            <circle cx={n.x} cy={n.y} r="3" />
            <text x={n.x} y={n.y}>
              {s.n}
            </text>
          </g>
        ) : null;
      })}

      {pick &&
        map.nodes
          .filter((n) => n.kind === "home")
          .map((n) => {
            const on = n.id === selected;
            return (
              <g
                key={n.id}
                className={`pick ${on ? "on" : ""}`}
                role="button"
                tabIndex={0}
                aria-pressed={on}
                aria-label={`Home in ${n.area ?? "the city"}, stop ${n.id}`}
                onClick={() => onPick(n.id)}
                onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onPick(n.id))}
              >
                <circle cx={n.x} cy={n.y} r="4.4" className="hit" />
                {on && <circle cx={n.x} cy={n.y} r="2.4" className="pulse" />}
                <circle cx={n.x} cy={n.y} r={on ? 2.4 : 1.5} className="dot" />
              </g>
            );
          })}
    </svg>
  );
}
