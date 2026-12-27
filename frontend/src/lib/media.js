import { useEffect, useState } from "react";
import { useApp } from "../lib/app.js";

// Photos and files need the sign-in token, so they load through the API client and show
// from memory. Files never change, so one download per file is enough.
const cache = new Map();

export function mediaUrl(api, id) {
  if (!cache.has(id)) {
    const load = api.media(id).then((blob) => URL.createObjectURL(blob));
    load.catch(() => cache.delete(id));
    cache.set(id, load);
  }
  return cache.get(id);
}

export function useMedia(id) {
  const { api } = useApp();
  const [state, setState] = useState({ url: null, failed: false });
  useEffect(() => {
    if (!id) return setState({ url: null, failed: false });
    let alive = true;
    mediaUrl(api, id).then(
      (url) => alive && setState({ url, failed: false }),
      () => alive && setState({ url: null, failed: true }),
    );
    return () => {
      alive = false;
    };
  }, [api, id]);
  return state;
}

// Phone photos are several megabytes. Redraw them smaller, which also drops location data.
export async function shrink(file, max = 1600, square = false) {
  const image = await createImageBitmap(file);
  const side = Math.min(image.width, image.height);
  const [w, h] = square ? [side, side] : [image.width, image.height];
  const scale = Math.min(1, max / Math.max(w, h));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(w * scale));
  canvas.height = Math.max(1, Math.round(h * scale));
  const pen = canvas.getContext("2d");
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, canvas.width, canvas.height);
  pen.drawImage(image, (image.width - w) / 2, (image.height - h) / 2, w, h, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.84));
  return { blob, width: canvas.width, height: canvas.height };
}

export function save(url, name) {
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
}
