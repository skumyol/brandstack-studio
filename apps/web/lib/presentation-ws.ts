const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "/api";
export function presentationSocket(path: string) {
  const url = new URL(API_BASE, window.location.origin);
  const basePath = url.pathname === "/" ? "" : url.pathname.replace(/\/$/, "");
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  url.pathname = `${basePath}${path}`;
  return new WebSocket(url.toString());
}
