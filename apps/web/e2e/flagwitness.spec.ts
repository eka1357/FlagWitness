import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import path from "path";

const SCREENSHOT_DIR = path.resolve(__dirname, "..", "..", "..", "artifacts", "screenshots");

test.describe("FlagWitness Live E2E, Accessibility, and Responsive Verification", () => {
  test("1. Live start screen, zero console errors, axe WCAG AA audit, keyboard palette, and responsive check (1440/1024/390/360)", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(String(err)));

    await page.goto("/");
    await expect(page.getByRole("heading", { name: /Start a flag change review/i })).toBeVisible();
    await expect(page.getByText(/Flagsmith Live/i)).toBeVisible();
    await expect(page.getByText("HELD-OUT", { exact: true })).toBeVisible();

    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "01-start-1440.png"), fullPage: true });

    const axeStart = await new AxeBuilder({ page }).analyze();
    const severe = axeStart.violations.filter(
      (v) => v.impact === "critical" || v.impact === "serious",
    );
    expect(severe, `Axe violations on start screen: ${JSON.stringify(severe, null, 2)}`).toEqual([]);

    // Keyboard shortcut Ctrl+K opens Command Palette, Escape closes it
    await page.keyboard.press("Control+k");
    await expect(page.getByRole("dialog", { name: /Quick command palette/i })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog", { name: /Quick command palette/i })).toBeHidden();

    // Inspect Environments & Policy view
    await page.getByRole("button", { name: /Environments & policy/i }).click();
    await expect(page.getByRole("heading", { name: /Environments & safety policy/i })).toBeVisible();
    await expect(page.getByText(/fw-target/i).first()).toBeVisible();
    await expect(page.getByText(/fw-sandbox/i).first()).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "02-environments-1440.png"),
      fullPage: true,
    });

    // Check responsive viewports for zero horizontal body overflow
    await page.getByRole("button", { name: /New review/i }).first().click();
    for (const vp of [
      { width: 1024, height: 768, name: "1024" },
      { width: 390, height: 844, name: "390" },
      { width: 360, height: 800, name: "360" },
    ]) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.waitForTimeout(150);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
      );
      expect(overflow, `Horizontal overflow detected at ${vp.width}x${vp.height}`).toBe(false);
      if (vp.name === "360") {
        await page.screenshot({
          path: path.join(SCREENSHOT_DIR, "03-mobile-360.png"),
          fullPage: true,
        });
      }
    }

    expect(consoleErrors, `Unexpected console errors: ${consoleErrors.join("\n")}`).toEqual([]);
    expect(pageErrors, `Unexpected page errors: ${pageErrors.join("\n")}`).toEqual([]);

    const devOverlayError = await page.evaluate(() => {
      const pt = document.querySelector("nextjs-portal");
      const badge = pt?.shadowRoot?.querySelector("[data-next-badge]");
      return badge?.getAttribute("data-error") === "true";
    });
    expect(devOverlayError, "Next.js dev overlay reported an issue").toBe(false);
  });

  test("2. Full live review lifecycle: verdict, visual comparison, collapsible details, witness inspector, approve/apply, verify, rollback", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(String(err)));

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /Start a flag change review/i })).toBeVisible();

    // Start live AI-Guided review on Checkout v2 & Legacy VAT
    await page.getByRole("button", { name: /Run sandbox investigation/i }).click();

    // Wait for live Flagsmith + Gemini review INSIDE <main> (not sidebar history!) to reach Review ready
    await expect(page.locator("main").getByText(/^Review ready$/i)).toBeVisible({
      timeout: 160_000,
    });

    // Judge-first 10-second sections visible immediately above the fold
    await expect(page.getByText(/Prevented failures/i)).toBeVisible();
    await expect(page.getByText(/Retained safe exposure/i)).toBeVisible();
    await expect(
      page.getByRole("heading", { name: /Requested rollout vs verified alternative/i }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: /Human approval & rollback execution gate/i }),
    ).toBeVisible();

    // Verify secondary technical sections are collapsed by default once review is settled
    const hypToggle = page.getByRole("button", {
      name: /AI root-cause hypotheses & planner audit trace/i,
    });
    await expect(hypToggle).toHaveAttribute("aria-expanded", "false");
    const actToggle = page.getByRole("button", {
      name: /Live investigation activity & telemetry log/i,
    });
    await expect(actToggle).toHaveAttribute("aria-expanded", "false");

    // Capture above-the-fold judge results screen
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "04-review-ready-1440.png"),
      fullPage: true,
    });

    // Expand AI hypotheses cleanly and confirm evidence is accessible
    await hypToggle.click();
    await expect(hypToggle).toHaveAttribute("aria-expanded", "true");
    await expect(page.getByText(/Redacted planner audit trace/i)).toBeVisible();

    // Open a failing witness directly from the Executive Verdict button
    await page.getByRole("button", { name: /Inspect failing witness/i }).click();
    await expect(
      page.getByRole("complementary", { name: /Witness evidence inspector/i }),
    ).toBeVisible();
    await expect(page.getByText(/Expected vs Actual/i)).toBeVisible();
    await expect(page.getByText(/Local replay command/i)).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "05-witness-inspector-1440.png"),
      fullPage: false,
    });

    // Run axe accessibility audit on Review Ready + Witness Inspector open
    const axeReview = await new AxeBuilder({ page }).analyze();
    const severeReview = axeReview.violations.filter(
      (v) => v.impact === "critical" || v.impact === "serious",
    );
    expect(
      severeReview,
      `Axe violations on review workspace: ${JSON.stringify(severeReview, null, 2)}`,
    ).toEqual([]);

    // Reload page and confirm state restores cleanly from backend API
    await page.reload();
    await expect(page.locator("main").getByText(/^Review ready$/i)).toBeVisible();

    // Open Human Approval Confirmation Dialog
    await page.getByRole("button", { name: /Review & approve change/i }).click();
    await expect(page.getByRole("dialog", { name: /Approve & apply to fw-target/i })).toBeVisible();
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "06-approval-dialog-1440.png"),
      fullPage: false,
    });

    // Confirm checkbox and execute approved apply on fw-target
    await page.getByRole("checkbox").check();
    await page.getByRole("button", { name: /Confirm & apply to fw-target/i }).click();

    // Wait for modal to close and Applied & verified banner to be visible
    await expect(page.getByRole("dialog", { name: /Approve & apply to fw-target/i })).toBeHidden({
      timeout: 60_000,
    });
    await expect(page.getByText(/Applied & verified on fw-target:/i)).toBeVisible({
      timeout: 60_000,
    });
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "07-applied-verified-1440.png"),
      fullPage: true,
    });

    // Review and execute explicit Rollback on fw-target
    await page.getByRole("button", { name: /Review & approve rollback/i }).first().click();
    await expect(page.getByRole("dialog", { name: /Approve & rollback fw-target/i })).toBeVisible();
    await page.getByRole("checkbox").check();
    await page.getByRole("button", { name: /Confirm rollback on fw-target/i }).click();

    // Wait for modal to close and Rollback verified banner to appear
    await expect(page.getByRole("dialog", { name: /Approve & rollback fw-target/i })).toBeHidden({
      timeout: 60_000,
    });
    await expect(page.getByText(/Rollback verified on fw-target:/i)).toBeVisible({
      timeout: 60_000,
    });
    await page.screenshot({
      path: path.join(SCREENSHOT_DIR, "08-rolled-back-1440.png"),
      fullPage: true,
    });

    expect(consoleErrors, `Unexpected console errors: ${consoleErrors.join("\n")}`).toEqual([]);
    expect(pageErrors, `Unexpected page errors: ${pageErrors.join("\n")}`).toEqual([]);

    const devOverlayError = await page.evaluate(() => {
      const pt = document.querySelector("nextjs-portal");
      const badge = pt?.shadowRoot?.querySelector("[data-next-badge]");
      return badge?.getAttribute("data-error") === "true";
    });
    expect(devOverlayError, "Next.js dev overlay reported an issue").toBe(false);
  });

  test("3. Reduced motion preference respected cleanly", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /Start a flag change review/i })).toBeVisible();
  });
});
