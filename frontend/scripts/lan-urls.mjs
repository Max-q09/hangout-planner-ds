import os from "node:os";

// Addresses a phone on the same Wi-Fi or hotspot can use to reach this laptop.
// Real Wi-Fi and Ethernet adapters come first. VPNs (Cloudflare WARP, Tailscale use
// 100.64.0.0/10) and virtual adapters (WSL, Hyper-V, VirtualBox, Docker) come last,
// because phones on the hotspot can't reach them.
const VIRTUAL = /warp|tailscale|zerotier|vpn|vethernet|wsl|hyper-v|virtualbox|vmware|docker|loopback|utun|tun|tap/i;
const PHYSICAL = /wi-?fi|wlan|wireless|ethernet|^en\d|^eth\d/i;

function rank(name, ip) {
  const [a, b] = ip.split(".").map(Number);
  const cgnat = a === 100 && b >= 64 && b <= 127;
  if (VIRTUAL.test(name) || cgnat) return 3;
  if (PHYSICAL.test(name)) return 0;
  return ip.startsWith("192.168.") || ip.startsWith("172.20.10.") ? 1 : 2;
}

export function lanUrls(port) {
  const found = [];
  for (const [name, addrs] of Object.entries(os.networkInterfaces())) {
    for (const a of addrs ?? []) {
      if (a.family === "IPv4" && !a.internal) found.push({ ip: a.address, r: rank(name, a.address) });
    }
  }
  return found.sort((x, y) => x.r - y.r).map((x) => `http://${x.ip}:${port}`);
}
