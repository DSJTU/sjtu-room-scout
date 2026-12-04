import { describe, expect, it } from "vitest";
import { ApiError } from "../api";
import { friendlyError, friendlySourceError } from "./errors";

describe("friendly API errors", () => {
  it("keeps source failures distinct from empty results", () => {
    expect(friendlySourceError("source_unavailable")).toMatchObject({
      message: "校方数据暂时不可用。",
      retry: true,
    });
    expect(friendlySourceError("source_timeout")).toMatchObject({
      message: "校方数据读取超时。",
      retry: true,
    });
    expect(friendlySourceError("source_unavailable").detail).toMatch(/不代表没有空教室/);
  });

  it("maps API codes without exposing upstream error text", () => {
    expect(friendlyError(new ApiError("HTTPError", 500, "source_unavailable"))).toMatchObject({
      message: "校方数据暂时不可用。",
      retry: true,
    });
    expect(friendlyError(new ApiError("找不到这栋教学楼。", 404, "not_found"))).toMatchObject({
      message: "找不到这栋教学楼。",
      retry: false,
    });
    expect(friendlyError(new ApiError("参数错误", 400, "invalid_query"))).toMatchObject({
      message: "参数错误",
      retry: false,
    });
  });

  it("falls back to a generic network message", () => {
    expect(friendlyError(new Error("fetch failed"))).toMatchObject({
      message: "请求失败。",
      retry: true,
    });
  });
});
