import { afterEach, describe, expect, it, vi } from "vitest";
import { logVoiceDiagnostic } from "./voiceDiagnostics";

describe("voice diagnostics", () => {
  afterEach(() => vi.restoreAllMocks());

  it("logs a timestamped text event without any audio payload", () => {
    const info = vi.spyOn(console, "info").mockImplementation(() => {});
    logVoiceDiagnostic("transcript", { locale: "en-IN", transcript: "my hemoglobin result" }, new Date("2026-11-21T12:00:00.000Z"));

    expect(info).toHaveBeenCalledWith("[HealthWise voice]", {
      timestamp: "2026-11-21T12:00:00.000Z",
      event: "transcript",
      locale: "en-IN",
      transcript: "my hemoglobin result",
    });
    expect(JSON.stringify(info.mock.calls)).not.toMatch(/audio|blob|stream/i);
  });
});
