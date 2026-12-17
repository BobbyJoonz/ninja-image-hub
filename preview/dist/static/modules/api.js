import { S } from "./state.js";

function fieldName(item) {
  if (!item || typeof item !== "object" || !Array.isArray(item.loc)) return "";
  return item.loc.filter((part) => part !== "body" && part !== "query" && part !== "path").join(".");
}

/** Turn FastAPI's string or array detail into one readable sentence. */
export function formatApiDetail(detail, fallback = "Request failed") {
  if (typeof detail === "string") return detail || fallback;
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          const field = fieldName(item);
          const msg = item.msg || item.message || "";
          if (!msg) return "";
          return field ? `${field}: ${msg}` : String(msg);
        }
        return String(item ?? "");
      })
      .filter(Boolean);
    return parts.join(" · ") || fallback;
  }
  if (detail && typeof detail === "object") {
    if (typeof detail.message === "string" && detail.message) return detail.message;
    try {
      return JSON.stringify(detail);
    } catch {
      return fallback;
    }
  }
  return fallback;
}

/** Per-field messages from a FastAPI 422 body: [{ field, message }]. */
export function extractFieldErrors(detail) {
  if (!Array.isArray(detail)) return [];
  return detail
    .filter((item) => item && typeof item === "object" && (item.msg || item.message))
    .map((item) => ({
      field: fieldName(item),
      message: String(item.msg || item.message),
    }));
}

async function handleResponse(response, path) {
  let data;
  try {
    data = await response.json();
  } catch {
    data = { detail: "Unexpected server response." };
  }
  if (response.status === 401 && path !== "/api/auth/login") {
    document.dispatchEvent(new Event("session-expired"));
    throw Error("Session expired. Please sign in.");
  }
  if (!response.ok) {
    const detail = data.detail ?? data.error ?? data.error?.message ?? "Request failed";
    const error = Error(formatApiDetail(detail));
    error.status = response.status;
    error.fields = extractFieldErrors(data.detail);
    throw error;
  }
  return data;
}

export async function api(path, opts = {}) {
  const method = opts.method || "GET",
    headers = {
      Accept: "application/json",
      ...(opts.body ? { "Content-Type": "application/json" } : {}),
      ...(method !== "GET" ? { "X-CSRF-Token": S.csrf } : {}),
    };
  const r = await fetch(path, {
    ...opts,
    method,
    headers: { ...headers, ...opts.headers },
    credentials: "same-origin",
    signal: opts.signal || AbortSignal.timeout(15000),
  });
  return handleResponse(r, path);
}

/** Multipart upload for reference images (the only body allowed above 64 KiB). */
export async function apiUpload(path, formData, opts = {}) {
  const r = await fetch(path, {
    method: "POST",
    body: formData,
    headers: { Accept: "application/json", "X-CSRF-Token": S.csrf },
    credentials: "same-origin",
    signal: opts.signal || AbortSignal.timeout(180000),
  });
  return handleResponse(r, path);
}
