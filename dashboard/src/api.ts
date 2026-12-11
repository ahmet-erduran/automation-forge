export type JsonObject = Record<string, unknown>;
export type Identity = { username: string; role: "viewer" | "operator" | "admin" };
export type Workflow = {
  slug: string; title: string; example: JsonObject; options: JsonObject;
  input_schema: JsonObject; config_schema: JsonObject;
};
export type Execution = {
  id: string; workflow: string; status: string; requested_by: string;
  created_at: string; started_at: string | null; finished_at: string | null; redacted_at: string | null;
  approved_by: string | null; approved_at: string | null;
  attempts: number;
  error: string | null; error_code: string | null; provider: string | null;
  input_tokens: number; output_tokens: number; estimated_cost_usd: number;
};
export type Detail = Execution & {
  approval: Record<string, string> | null;
  payload: JsonObject; options: JsonObject; result: JsonObject | null;
};
export type QueueHealth = {
  ready: number; oldest_ready_seconds: number; expired_leases: number;
  threshold_seconds: number; alert: boolean;
};
export type Stats = {
  counts: Record<string, number>;
  usage: { provider: string; input_tokens: number; output_tokens: number; estimated_cost_usd: number }[];
};

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Forge-Client", "dashboard");
  if (init.body) headers.set("Content-Type", "application/json");
  const response = await fetch("/api" + path, { ...init, headers, credentials: "same-origin", cache: "no-store" });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    let detail = body?.detail;
    if (Array.isArray(detail)) {
      detail = detail.map((error) => error.location?.join(".") + " (" + error.kind + ")").join(", ");
    }
    throw new ApiError(response.status, typeof detail === "string" ? detail : `Request failed (${response.status}).`);
  }
  if (response.status === 204) return undefined as T;
  return await response.json() as T;
}

export function asObject(value: string): JsonObject {
  const parsed: unknown = JSON.parse(value);
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("Enter a JSON object.");
  return parsed as JsonObject;
}

export const formatJson = (value: unknown) => JSON.stringify(value, null, 2);
export const usd = (value: number) => new Intl.NumberFormat("en-US", {
  style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 8,
}).format(value);
export const time = (value: string | null) => {
  if (!value) return "—";
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : value + "Z").toLocaleString();
};
export const words = (value: string) => value.replaceAll("_", " ");
