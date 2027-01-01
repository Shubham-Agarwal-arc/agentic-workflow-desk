export type ApiErrorCode =
  | "unauthorized" | "forbidden" | "not_found" | "conflict"
  | "validation_error" | "rate_limited" | "server_error" | "network_error";

export class ApiError extends Error {
  readonly status: number;
  readonly code: ApiErrorCode;
  readonly requestId?: string;

  constructor(message: string, status: number, code: ApiErrorCode, requestId?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

type ApiOptions = Omit<RequestInit, "body"> & {
  accessToken: string;
  orgId?: string;
  body?: unknown;
  idempotencyKey?: string;
};

function errorCode(status: number): ApiErrorCode {
  if (status === 401) return "unauthorized";
  if (status === 403) return "forbidden";
  if (status === 404) return "not_found";
  if (status === 409) return "conflict";
  if (status === 422) return "validation_error";
  if (status === 429) return "rate_limited";
  return status >= 500 ? "server_error" : "validation_error";
}

export async function apiRequest<T>(path: string, options: ApiOptions): Promise<T> {
  const base = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");
  if (!base) {
    throw new ApiError("The workspace API has not been configured.", 0, "network_error");
  }

  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  headers.set("Authorization", `Bearer ${options.accessToken}`);
  if (options.body !== undefined) headers.set("Content-Type", "application/json");
  if (options.orgId) headers.set("X-AWD-Organization", options.orgId);
  if (options.idempotencyKey) headers.set("Idempotency-Key", options.idempotencyKey);

  let response: Response;
  try {
    response = await fetch(`${base}${path}`, {
      ...options,
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
  } catch {
    throw new ApiError("The API could not be reached. Check your connection and retry.", 0, "network_error");
  }

  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const data = payload && typeof payload === "object" ? payload as Record<string, unknown> : {};
    const nested = data.error && typeof data.error === "object"
      ? data.error as Record<string, unknown> : data;
    const requestId = typeof data.request_id === "string" ? data.request_id : undefined;
    const safeMessages: Record<number, string> = {
      401: "Your session has expired. Sign in again.",
      403: "You do not have permission to do that.",
      404: "This item is no longer available.",
      409: "This item changed or the request conflicts with current data. Refresh and try again.",
      422: "Some information is invalid. Review the fields and try again.",
      429: "A usage limit has been reached. Please wait before retrying.",
    };
    const message = safeMessages[response.status]
      ?? (response.status >= 500 ? "The service is temporarily unavailable. Try again shortly."
        : "The request could not be completed.");
    throw new ApiError(message, response.status, errorCode(response.status), requestId);
  }

  return payload as T;
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}
