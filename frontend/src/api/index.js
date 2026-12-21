import { plannerApi } from "./w2-client.js";
import { mockApi } from "./mock.js";

// The one switch between the in-browser mock and the real backend.
// Set VITE_API_MODE=mock (see .env.mock) to run without Python.
export const MODE = import.meta.env.VITE_API_MODE === "mock" ? "mock" : "real";

export function makeApi(token = "") {
  return MODE === "mock" ? mockApi(token) : plannerApi(import.meta.env.VITE_API_BASE || "/api", token);
}

export { encodeSlots, decodeSlots, slotTime } from "./w2-client.js";
