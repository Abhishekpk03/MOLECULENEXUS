import { z } from "zod";
export class ApiError extends Error {
  constructor(public status: number, message: string, public fields?: {
    field: string;
    message: string;
  }[]) {
    super(message);
    this.name = "ApiError";
  }
}
const errorSchema = z.object({ detail: z.string().optional(), errors: z.array(z.object({ field: z.string(), message: z.string() })).optional() });
export function csrfToken(): string {
  if (typeof document === "undefined")
    return "";
  return document.cookie.split("; ").find(cookie => cookie.startsWith("nexus_csrf="))?.split("=").slice(1).join("=") || "";
}
export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (!(options.body instanceof FormData) && options.body)
    headers.set("Content-Type", "application/json");
  if (options.method && !["GET", "HEAD"].includes(options.method))
    headers.set("X-Nexus-CSRF", csrfToken());
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      ...options, headers, credentials: "same-origin", cache: "no-store"
    });
  }
  catch {
    throw new ApiError(0, "The API could not be reached. Check the backend service and retry.");
  }
  if (!response.ok) {
    let message = "The request could not be completed.";
    let fields: {
      field: string;
      message: string;
    }[] | undefined;
    try {
      const parsed = errorSchema.safeParse(await response.json());
      if (parsed.success) {
        message = parsed.data.detail || message;
        fields = parsed.data.errors;
      }
    }
    catch { /* The proxy may return a non-JSON transport error. */ }
    if (response.status === 401 && typeof window !== "undefined")
      window.dispatchEvent(new Event("nexus:unauthenticated"));
    if (fields?.length)
      message += ` ${fields[0].field.replace("body.", "")} — ${fields[0].message}`;
    throw new ApiError(response.status, message, fields);
  }
  return await response.json() as T;
}
export function mutate<T>(path: string, body?: unknown, method = "POST") {
  return api<T>(path, { method, body: body instanceof FormData ? body : body === undefined ? undefined : JSON.stringify(body) });
}
export function queryString(values: Record<string, string | number | null | undefined>): string {
  const parameters = new URLSearchParams();
  Object.entries(values).forEach(([name, value]) => {
    if (value !== undefined && value !== null && value !== "")
      parameters.set(name, String(value));
  });
  return parameters.size ? `?${parameters.toString()}` : "";
}
export function fileUrl(key: string, download = false): string {
  return `/api/v1/files/${key.split("/").map(encodeURIComponent).join("/")}${download ? "?download=true" : ""}`;
}
export const projectSchema = z.object({
  name: z.string().min(2, "Give the project a name."), disease_area: z.string(), description: z.string()
});
export const moleculeSchema = z.object({
  name: z.string().min(1), smiles: z.string().min(1, "Enter a SMILES string."), source_url: z.string().min(1)
});
export const loginSchema = z.object({ email: z.email("Enter a valid email address."), password: z.string().min(1, "Enter your password.") });
