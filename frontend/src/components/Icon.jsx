const PATHS = {
  back: "M15 5l-7 7 7 7",
  plus: "M12 5v14M5 12h14",
  send: "M5 12h13M13 6l6 6-6 6",
  close: "M6 6l12 12M18 6L6 18",
  people: "M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM3 20c0-3.3 2.7-6 6-6s6 2.7 6 6M16 4.5a3.5 3.5 0 010 6.5M18 14c2 .7 3 2.7 3 6",
  qr: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 18h2v2h-2zM14 18h2M18 14h2",
  grip: "M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01",
  map: "M9 4L3 6v14l6-2 6 2 6-2V4l-6 2-6-2zM9 4v14M15 6v14",
  list: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
  check: "M5 12.5l4.5 4.5L19 7",
  chat: "M4 5.5h16v11H10l-4.5 3.5v-3.5H4z",
  calendar: "M5 6h14v14H5zM5 10.5h14M9 3.5V7M15 3.5V7",
  user: "M12 11.5a4 4 0 100-8 4 4 0 000 8zM4.5 20.5c0-4 3.4-6.5 7.5-6.5s7.5 2.5 7.5 6.5",
  search: "M10.5 17a6.5 6.5 0 100-13 6.5 6.5 0 000 13zM15.5 15.5L20.5 20.5",
  smile: "M12 20.5a8.5 8.5 0 100-17 8.5 8.5 0 000 17zM8.5 14c.8 1.3 2 2 3.5 2s2.7-.7 3.5-2M9 9.5h.01M15 9.5h.01",
  mic: "M12 14.5a3 3 0 003-3v-5a3 3 0 00-6 0v5a3 3 0 003 3zM5.5 11.5a6.5 6.5 0 0013 0M12 18v3",
  photo: "M4 5h16v14H4zM4 16l4.5-4.5 4 4L15 13l5 4.5M15 9h.01",
  file: "M6 3.5h8l4.5 4.5v12.5H6zM14 3.5V8h4.5",
  place: "M12 21s-6.5-6-6.5-11a6.5 6.5 0 0113 0c0 5-6.5 11-6.5 11zM12 12.3a2.3 2.3 0 100-4.6 2.3 2.3 0 000 4.6z",
  vote: "M4 6h10M4 12h16M4 18h6",
  route: "M6 19.5a2 2 0 100-4 2 2 0 000 4zM18 8.5a2 2 0 100-4 2 2 0 000 4zM8 17.5h6.5a3 3 0 000-6h-5a3 3 0 010-6H16",
  reply: "M9.5 6L4 11.5 9.5 17M4.5 11.5H14c3.5 0 6 2 6 6.5",
  forward: "M14.5 6l5.5 5.5-5.5 5.5M19.5 11.5H10c-3.5 0-6 2-6 6.5",
  copy: "M9 9h11v11H9zM15 9V4H4v11h5",
  edit: "M4.5 19.5l1-4.5L16 4.5l3.5 3.5L9 18.5z",
  trash: "M5 7h14M9.5 7V4.5h5V7M7 7l1 13h8l1-13",
  star: "M12 4l2.4 5 5.6.7-4.1 3.8 1.1 5.5-5-2.7-5 2.7 1.1-5.5L4 9.7 9.6 9z",
  info: "M12 20.5a8.5 8.5 0 100-17 8.5 8.5 0 000 17zM12 11v5M12 8h.01",
  mute: "M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM16 10l4.5 4.5M20.5 10L16 14.5",
  pin: "M9 4h6l-1 6 3 3.5H7L10 10zM12 13.5V20",
  archive: "M4 5h16v4H4zM5.5 9v10.5h13V9M10 13h4",
  more: "M12 6h.01M12 12h.01M12 18h.01",
  down: "M6 9.5l6 6 6-6",
  tick: "M6 12.5l4 4L18 8",
  ticks: "M2.5 12.5l4 4L14 8M11 15l1.5 1.5L20.5 8",
  clock: "M12 20a8 8 0 100-16 8 8 0 000 16zM12 8v4.5l3 1.5",
  alert: "M12 20.5a8.5 8.5 0 100-17 8.5 8.5 0 000 17zM12 7.5v5.5M12 16.3h.01",
  camera: "M4 7.5h3.5L9 5h6l1.5 2.5H20V19H4zM12 16.5a3.5 3.5 0 100-7 3.5 3.5 0 000 7z",
  play: "M8 5.5l11 6.5-11 6.5z",
  pause: "M8.5 6v12M15.5 6v12",
  download: "M12 4v11M7.5 11l4.5 4.5 4.5-4.5M5 20h14",
  link: "M10 14a4 4 0 005.7 0l3-3A4 4 0 0013 5.3l-1 1M14 10a4 4 0 00-5.7 0l-3 3A4 4 0 0011 18.7l1-1",
  logout: "M14 4h4a2 2 0 012 2v12a2 2 0 01-2 2h-4M10 16l-4-4 4-4M6 12h10",
};

export function Icon({ name, size = 22 }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={name === "grip" || name === "more" ? 3 : 1.9}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
