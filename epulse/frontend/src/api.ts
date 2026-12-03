export class ApiError extends Error {
  status: number; detail: any;
  constructor(status: number, detail: any) {
    super(typeof detail === "string" ? detail : "Error");
    this.status = status; this.detail = detail;
  }
}

async function call(method: string, url: string, body?: any) {
  const isForm = body instanceof FormData;
  const r = await fetch("/api" + url, {
    method, credentials: "same-origin",
    headers: { "X-EPulse": "1", ...(body && !isForm ? { "Content-Type": "application/json" } : {}) },
    body: body ? (isForm ? body : JSON.stringify(body)) : undefined,
  });
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    let d = data?.detail ?? r.statusText;
    if (Array.isArray(d)) d = d.map((x: any) => x.msg || "").join(". ");
    throw new ApiError(r.status, d);
  }
  return data;
}

export const api = {
  get: (u: string) => call("GET", u),
  post: (u: string, b?: any) => call("POST", u, b ?? {}),
  put: (u: string, b?: any) => call("PUT", u, b),
  del: (u: string) => call("DELETE", u),
};
