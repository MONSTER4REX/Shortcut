export type Json = any; // API payloads are validated server side; the client renders what it gets.

let currentUser = "u_rahul";
export function setApiUser(id: string) {
  currentUser = id;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function handle(res: Response) {
  const ct = res.headers.get("content-type") || "";
  const body = ct.includes("json") ? await res.json() : await res.text();
  if (!res.ok) {
    const detail = typeof body === "object" ? body.detail ?? body : body;
    const msg = typeof detail === "string" ? detail : detail?.message || JSON.stringify(detail);
    throw new ApiError(res.status, msg || `Request failed (${res.status})`);
  }
  return body;
}

export async function api(path: string, opts: { method?: string; body?: Json; form?: FormData } = {}) {
  const headers: Record<string, string> = { "X-Demo-User": currentUser };
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const res = await fetch(`/api/v1${path}`, { method: opts.method || (body ? "POST" : "GET"), headers, body });
  return handle(res);
}
