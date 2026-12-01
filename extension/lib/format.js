// Small display helpers shared by the popup and options page.

export function ago(ms, now = Date.now()) {
  if (!ms) return "Never";
  const minutes = Math.round((now - ms) / 60000);
  if (minutes < 1) return "Just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return new Date(ms).toLocaleDateString();
}

export function duration(ms) {
  const minutes = Math.floor(ms / 60000);
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** Midnight today in IST (the tracker's day boundary), as epoch ms. */
export function istMidnight(now = Date.now()) {
  const offset = (5 * 60 + 30) * 60000;
  const day = 24 * 60 * 60000;
  return Math.floor((now + offset) / day) * day - offset;
}
