import { useEffect, useState } from "react";
import QRCode from "qrcode";

// eslint-disable-next-line no-undef
export const LAN_URLS = typeof __LAN_URLS__ !== "undefined" ? __LAN_URLS__ : [];

// Hosted copies are always on https. The laptop demo is plain http on the local network.
export const ONLINE = location.protocol === "https:";

export function phoneUrl() {
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
  if (!local) return location.origin;
  return LAN_URLS[0] || null;
}

export function Qr({ url }) {
  const [svg, setSvg] = useState("");
  useEffect(() => {
    QRCode.toString(url, { type: "svg", margin: 0, color: { dark: "#17202b", light: "#ffffff" } }).then(setSvg);
  }, [url]);
  return <div className="qr" role="img" aria-label={`QR code for ${url}`} dangerouslySetInnerHTML={{ __html: svg }} />;
}
