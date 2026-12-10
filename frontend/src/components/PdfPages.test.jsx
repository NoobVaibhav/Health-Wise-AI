import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

const pdf = vi.hoisted(() => ({ pages: 3, fail: false, destroyed: 0, rendered: [], cancelled: 0 }));
vi.mock("pdfjs-dist/legacy/build/pdf.min.mjs", () => ({
  GlobalWorkerOptions: {},
  getDocument: () => ({ promise: pdf.fail ? Promise.reject(new Error("bad pdf")) : Promise.resolve({
    numPages: pdf.pages, destroy: () => { pdf.destroyed += 1; },
    getPage: async (n) => ({ getViewport: ({ scale }) => ({ width: 600 * scale, height: 800 * scale }), render: () => { pdf.rendered.push(n); return { promise: Promise.resolve(), cancel: () => { pdf.cancelled += 1; } }; } }),
  }) }),
}));
vi.mock("pdfjs-dist/legacy/build/pdf.worker.min.mjs?url", () => ({ default: "/worker.js" }));
import PdfPages from "./PdfPages";

const blob = new Blob(["%PDF-1.4"], { type: "application/pdf" });
beforeEach(() => { Object.assign(pdf, { pages: 3, fail: false, destroyed: 0, rendered: [], cancelled: 0 }); HTMLCanvasElement.prototype.getContext = () => ({}); blob.arrayBuffer = blob.arrayBuffer || (async () => new ArrayBuffer(8)); });

describe("PDF pages inside the app", () => {
  it("draws the first page and moves between pages with buttons that cannot go past either end", async () => {
    render(<PdfPages blob={blob} title="Report" />);
    expect(await screen.findByText("Page 1 of 3")).toBeTruthy();
    await waitFor(() => expect(pdf.rendered).toContain(1));
    expect(screen.getByRole("button", { name: "Previous page" }).disabled).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByText("Page 2 of 3")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(screen.getByRole("button", { name: "Next page" }).disabled).toBe(true);
    await waitFor(() => expect(pdf.rendered).toEqual(expect.arrayContaining([1, 2, 3])));
  });

  it("zooms in and out within limits", async () => {
    render(<PdfPages blob={blob} title="Report" />);
    await screen.findByText("Page 1 of 3");
    for (let i = 0; i < 20; i += 1) if (!screen.getByRole("button", { name: "Zoom in" }).disabled) await userEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(screen.getByRole("button", { name: "Zoom in" }).disabled).toBe(true);
    for (let i = 0; i < 20; i += 1) if (!screen.getByRole("button", { name: "Zoom out" }).disabled) await userEvent.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(screen.getByRole("button", { name: "Zoom out" }).disabled).toBe(true);
  });

  it("says plainly, and points to Download, when the PDF cannot be read", async () => {
    pdf.fail = true;
    render(<PdfPages blob={blob} title="Report" />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Use Download or Share/);
  });

  it("releases the document when it closes", async () => {
    const { unmount } = render(<PdfPages blob={blob} title="Report" />);
    await screen.findByText("Page 1 of 3");
    unmount();
    expect(pdf.destroyed).toBeGreaterThan(0);
  });
});
