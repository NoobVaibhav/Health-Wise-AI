import { afterEach, describe, expect, it, vi } from "vitest";

const printHtml = vi.hoisted(() => vi.fn());
vi.mock("./fileActions", () => ({ printHtml }));
import { printInvoice, printReceipt } from "./printDocument";

afterEach(() => { vi.restoreAllMocks(); printHtml.mockReset(); });

const invoice = { number: "INV-1", patient_name: "Rahul <script>alert(1)</script>", patient_code: "P1", lines: [{ description: "OPD & \"visit\"", quantity: 1, unit_price: 500, gst_percent: 0, amount: 500 }], subtotal: 500, tax: 0, total: 500, paid: 0, balance: 500 };

describe("printing a bill or a receipt", () => {
  it("goes through the shared hidden-frame print, never a popup (which is refused after an await and returned no window with noopener)", async () => {
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    printHtml.mockResolvedValue(true);
    expect(await printInvoice(invoice, { name: "City Hospital" })).toBe(true);
    expect(printHtml).toHaveBeenCalledTimes(1);
    expect(open).not.toHaveBeenCalled();
    expect(printHtml.mock.calls[0][0]).toBe("Invoice INV-1");
  });

  it("escapes everything that came from the server", async () => {
    printHtml.mockResolvedValue(true);
    await printInvoice(invoice, { name: "<b>Hospital</b>" });
    const html = printHtml.mock.calls[0][1];
    expect(html).not.toContain("<script>");
    expect(html).toContain("&lt;script&gt;");
    expect(html).toContain("&lt;b&gt;Hospital&lt;/b&gt;");
    expect(html).toContain("OPD &amp; &quot;visit&quot;");
  });

  it("a receipt prints the same way, and a failure is passed back to the caller", async () => {
    printHtml.mockResolvedValue(false);
    const receipt = { receipt_number: "R-1", patient_name: "Rahul", patient_code: "P1", received_at: "2026-11-06T10:00:00", invoice_number: "INV-1", invoice_total: 500, method: "CASH", amount: 500, balance_after: 0, received_by: "Priya", hospital: {} };
    expect(await printReceipt(receipt)).toBe(false);
    expect(printHtml.mock.calls[0][0]).toBe("Receipt R-1");
  });
});
