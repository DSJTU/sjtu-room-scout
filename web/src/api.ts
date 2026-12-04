import type {
  AvailabilityRequest,
  CampusAvailability,
  CampusBoard,
  CampusDirectory,
  ClockData,
  ErrorCode,
} from "./types";

const ERROR_CODES = new Set<ErrorCode>([
  "invalid_query",
  "not_found",
  "source_unavailable",
  "source_timeout",
  "internal_error",
]);

function isErrorCode(value: unknown): value is ErrorCode {
  return typeof value === "string" && ERROR_CODES.has(value as ErrorCode);
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: ErrorCode | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    signal,
    cache: "no-store",
    headers: { Accept: "application/json" },
  });
  const text = await response.text();
  let payload: unknown = null;
  if (text) {
    try {
      payload = JSON.parse(text) as unknown;
    } catch {
      payload = null;
    }
  }
  if (!response.ok) {
    const detail =
      payload && typeof payload === "object" && "error" in payload
        ? (payload as { error?: unknown }).error
        : null;
    const code =
      payload && typeof payload === "object" && "code" in payload
        ? (payload as { code?: unknown }).code
        : null;
    throw new ApiError(
      typeof detail === "string" ? detail : `请求失败 (${response.status})`,
      response.status,
      isErrorCode(code) ? code : null,
    );
  }
  if (!payload || typeof payload !== "object") {
    throw new Error("服务器返回了无效的响应。");
  }
  return payload as T;
}

function availabilityParams(query: AvailabilityRequest): string {
  const params = new URLSearchParams({
    start: query.start,
    minutes: String(query.minutes),
    requireClassAfter: query.requireClassAfter ? "1" : "0",
    minFreeAfter: String(query.minFreeAfter),
    roomKind: query.roomKind,
    limit: String(query.limit ?? 40),
  });
  if (query.campuses.length > 0) params.set("campuses", query.campuses.join(","));
  if (query.buildings.length > 0) params.set("buildings", query.buildings.join(","));
  if (query.maxOccupancy !== null) params.set("maxOccupancy", String(query.maxOccupancy));
  if (query.minSeats !== null) params.set("minSeats", String(query.minSeats));
  return params.toString();
}

export function fetchClock(signal?: AbortSignal): Promise<ClockData> {
  return request("/api/clock", signal);
}

export function fetchDirectory(signal?: AbortSignal): Promise<CampusDirectory> {
  return request("/api/directory", signal);
}

export function fetchAvailability(
  query: AvailabilityRequest,
  signal?: AbortSignal,
): Promise<CampusAvailability> {
  return request(`/api/availability?${availabilityParams(query)}`, signal);
}

export function fetchBoard(
  building: number,
  refreshCapacity = false,
  signal?: AbortSignal,
): Promise<CampusBoard> {
  const suffix = refreshCapacity ? "&refreshCapacity=1" : "";
  return request(`/api/board?building=${building}${suffix}`, signal);
}
