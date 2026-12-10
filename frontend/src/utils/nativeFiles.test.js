import { beforeEach, describe, expect, it, vi } from "vitest";

const plugins = vi.hoisted(() => ({ writeFile: vi.fn(), getUri: vi.fn(), share: vi.fn() }));
vi.mock("@capacitor/filesystem", () => ({ Directory: { Cache: "CACHE" }, Filesystem: { writeFile: plugins.writeFile, getUri: plugins.getUri } }));
vi.mock("@capacitor/share", () => ({ Share: { share: plugins.share } }));
import { nativeFileAdapter } from "./nativeFiles";

const file = { blob: new Blob(["%PDF-1.4"], { type: "application/pdf" }), name: "HealthWise_Report_2026-11-06.pdf" };
beforeEach(() => { Object.values(plugins).forEach((m) => m.mockReset()); plugins.writeFile.mockResolvedValue({}); plugins.getUri.mockResolvedValue({ uri: "file:///cache/healthwise/x.pdf" }); plugins.share.mockResolvedValue({}); });

describe("native file adapter", () => {
  it("writes the file to the app's cache and opens the system share sheet with it", async () => {
    await nativeFileAdapter.save(file);
    expect(plugins.writeFile).toHaveBeenCalledWith(expect.objectContaining({ path: "healthwise/HealthWise_Report_2026-11-06.pdf", directory: "CACHE", recursive: true, data: expect.any(String) }));
    expect(plugins.share).toHaveBeenCalledWith(expect.objectContaining({ url: "file:///cache/healthwise/x.pdf", title: file.name }));
  });

  it("closing the share sheet is not an error, any other failure is", async () => {
    plugins.share.mockRejectedValueOnce(new Error("Share canceled"));
    await expect(nativeFileAdapter.share(file)).resolves.toBeUndefined();
    plugins.share.mockRejectedValueOnce(new Error("no activity found"));
    await expect(nativeFileAdapter.open(file)).rejects.toThrow("no activity found");
  });

  it("does not share when the file could not be written", async () => {
    plugins.writeFile.mockRejectedValue(new Error("disk full"));
    await expect(nativeFileAdapter.save(file)).rejects.toThrow("disk full");
    expect(plugins.share).not.toHaveBeenCalled();
  });
});
