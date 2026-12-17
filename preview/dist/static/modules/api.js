import { S } from "./state.js";

const FIELD_LOC_PREFIXES = new Set(["body", "query", "path", "header", "cookie"]);

function fieldName(item) {
  if (!item || !Array.isArray(item.loc)) return "";
  const parts = item.loc.filter((part, index) => !(index === 0 && FIELD_LOC_PREFIXES.has(part)));
  return parts.join(".");
}

/** FastAPI 422 bodies carry `detail` as an array; render "field: message" text. */
function normalizeErrorDetail(detail, fallback = "Request failed") {
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => {
        if (item && typeof item === "object") {
          const field = fieldName(item);
          const message = item.msg || item.message || JSON.stringify(item);
          return field ? `${field}: ${message}` : String(message);
        }
        return String(item);
      })
      .filter((part) => part && part !== "undefined");
    if (parts.length) return parts.join("; ");
    return fallback;
  }
  if (typeof detail === "string" && detail) return detail;
  if (detail && typeof detail === "object") {
    const message = detail.msg || detail.message;
    if (message) return String(message);
    return JSON.stringify(detail);
  }
  return fallback;
}

function fieldErrorsFromDetail(detail) {
  if (!Array.isArray(detail)) return [];
  return detail
    .filter((item) => item && typeof item === "object")
    .map((item) => ({
      field: fieldName(item),
      message: String(item.msg || item.message || ""),
    }))
    .filter((item) => item.message);
}

async function handleResponse(response, path) {
  let data;
  try {
    data = await response.json();
  } catch {
    data = { detail: "Unexpected server response." };
  }
  const payload = data && typeof data === "object" ? data : {};
  if (response.status === 401 && path !== "/api/auth/login") {
    document.dispatchEvent(new Event("session-expired"));
    const error = Error("Session expired. Please sign in.");
    error.status = 401;
    throw error;
  }
  if (!response.ok) {
    const detail = payload.detail ?? payload.error ?? "Request failed";
    const error = Error(normalizeErrorDetail(detail));
    error.status = response.status;
    error.detail = detail;
    error.fieldErrors = fieldErrorsFromDetail(detail);
    throw error;
  }
  return data;
}

// Backwards-compatible names used by the Mission Control unit tests/documentation.
export const formatApiDetail = normalizeErrorDetail;
export const extractFieldErrors = fieldErrorsFromDetail;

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
