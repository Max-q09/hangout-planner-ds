import QRCode from "qrcode";
import { lanUrls } from "./lan-urls.mjs";

const urls = lanUrls(5173);
if (!urls.length) {
  console.log("\nNo network found. Join the same Wi-Fi or hotspot as the phones, then run this again.\n");
} else {
  console.log("\nScan with each phone (same Wi-Fi or hotspot as this laptop):\n");
  console.log(await QRCode.toString(urls[0], { type: "terminal", small: true }));
  console.log("  " + urls.join("\n  ") + "\n");
}
