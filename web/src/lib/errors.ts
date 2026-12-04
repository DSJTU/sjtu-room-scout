import { ApiError } from "../api";
import type { ErrorCode } from "../types";

export interface FriendlyError {
  message: string;
  detail: string | null;
  retry: boolean;
}

function sourceMessage(code: ErrorCode | null): FriendlyError {
  if (code === "source_timeout") {
    return {
      message: "校方数据读取超时。",
      detail: "这不代表没有空教室，请稍后重试。",
      retry: true,
    };
  }
  return {
    message: "校方数据暂时不可用。",
    detail: "这不代表没有空教室，请稍后重试。",
    retry: true,
  };
}

export function friendlySourceError(code: ErrorCode | null): FriendlyError {
  return sourceMessage(code);
}

export function friendlyError(error: unknown): FriendlyError {
  if (error instanceof ApiError) {
    if (error.code === "source_unavailable" || error.code === "source_timeout") {
      return sourceMessage(error.code);
    }
    if (error.code === "not_found") {
      return { message: "找不到这栋教学楼。", detail: "请重新选择教学楼。", retry: false };
    }
    if (error.code === "invalid_query" && error.message) {
      return { message: error.message, detail: null, retry: false };
    }
    if (error.code === "internal_error") {
      return { message: "服务器暂时无法完成请求。", detail: "请稍后重试。", retry: true };
    }
  }
  return {
    message: "请求失败。",
    detail: "请检查网络连接后重试。",
    retry: true,
  };
}
