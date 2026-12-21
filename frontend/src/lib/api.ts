import xior from 'xior';
import xiorProgressPlugin from "xior/plugins/progress";

export const API_BASE_URL = "/api";

export const api = xior.create({
  baseURL: API_BASE_URL
});

api.plugins.use(xiorProgressPlugin());
// The reason the server gave, such as "Wait for the current export or split to finish".
export function serverMessage(error: unknown) {
  const data = (error as { response?: { data?: unknown } } | null)?.response?.data;
  const detail = typeof data === "object" && data !== null ? (data as { detail?: unknown }).detail : data;
  if (typeof detail === "string" && detail.trim()) return detail;
  return error instanceof Error ? error.message : String(error);
}
