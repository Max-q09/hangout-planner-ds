import { useMemo } from "react";

// The few streets around one place, cropped from the city map.
export function SpotMap({ map, spot }) {
  const { at, lines } = useMemo(() => {
    const nodes = new Map(map.nodes.map((n) => [n.id, n]));
    const at = nodes.get(spot.nodeId);
    const near = (n) => Math.abs(n.x - at.x) < 34 && Math.abs(n.y - at.y) < 22;
    const lines = map.edges
      .map((e) => ({ mode: e.mode, a: nodes.get(e.from), b: nodes.get(e.to) }))
      .filter((e) => near(e.a) || near(e.b));
    return { at, lines };
  }, [map, spot]);
  return (
    <svg className="spot-map" viewBox={`${at.x - 24} ${at.y - 10} 48 20`} preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <g className="streets">
        {lines.map((e, i) => (
          <line key={i} x1={e.a.x} y1={e.a.y} x2={e.b.x} y2={e.b.y} className={e.mode} />
        ))}
      </g>
      <g className="spot-pin still">
        <circle cx={at.x} cy={at.y} r="2.6" />
        <circle cx={at.x} cy={at.y} r="1" className="core" />
      </g>
    </svg>
  );
}
