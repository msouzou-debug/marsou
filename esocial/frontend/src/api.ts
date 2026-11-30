export class ApiError extends Error {
  status: number; detail: any;
  constructor(status: number, detail: any) {
    super(typeof detail === "string" ? detail : "Error");
    this.status = status; this.detail = detail;
  }
}

async function call(method: string, url: string, body?: any, headers: Record<string, string> = {}) {
  const isForm = body instanceof FormData;
  const r = await fetch("/api" + url, {
    method, credentials: "same-origin",
    headers: { "X-ESocial": "1", ...(body && !isForm ? { "Content-Type": "application/json" } : {}), ...headers },
    body: body ? (isForm ? body : JSON.stringify(body)) : undefined,
  });
  if (r.status === 204) return null;
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    let d = data?.detail ?? r.statusText;
    if (Array.isArray(d)) d = d.map((x: any) => x.msg || "").join(". "); // FastAPI validation errors
    throw new ApiError(r.status, d);
  }
  return data;
}

export const api = {
  get: (u: string, h?: Record<string, string>) => call("GET", u, undefined, h),
  post: (u: string, b?: any, h?: Record<string, string>) => call("POST", u, b, h),
  put: (u: string, b?: any) => call("PUT", u, b),
  del: (u: string) => call("DELETE", u),
};
