const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1";

export interface ApiFieldError {
  type: string;
  location: Array<string | number>;
  message: string;
}

export interface ApiErrorDetails {
  fields?: ApiFieldError[];
  [key: string]: unknown;
}

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly code: string,
    public readonly status: number,
    public readonly details: ApiErrorDetails | null = null,
  ) {
    super(message);
  }
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
  token?: string,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${API_URL}${path}`, { ...options, headers });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new ApiError(
      payload?.error?.message ?? "No fue posible completar la solicitud",
      payload?.error?.code ?? "HTTP_ERROR",
      response.status,
      payload?.error?.details ?? null,
    );
  }
  return response.json() as Promise<T>;
}

export function queryString(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== "") search.set(key, String(value));
  });
  return search.toString();
}

export async function documentBlob(path: string, token: string, signal?: AbortSignal): Promise<Blob> {
  const response = await fetch(`${API_URL}${path}`, { headers: { Authorization: `Bearer ${token}` }, signal });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.error?.message ?? "No fue posible abrir el documento");
  }
  return response.blob();
}

export function saveDocumentBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url; link.download = filename; document.body.appendChild(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function downloadDocument(path: string, filename: string, token: string): Promise<void> {
  saveDocumentBlob(await documentBlob(path, token), filename);
}
