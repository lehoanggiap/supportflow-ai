import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch();
try {
  const p = await browser.newPage();
  p.setDefaultTimeout(4000);
  await p.goto(process.env.SF_SMOKE_URL);
  await p.getByLabel("Refund amount").fill("725");
  await p.getByRole("button", { name: "Approve", exact: true }).click();
  await p
    .getByText(/Refund of .725/)
    .first()
    .waitFor();
  await p.getByTitle("Test chat", { exact: true }).click();
  await p.getByText("Can I return order #10501?").click();
  await p.getByText(/Please confirm/).waitFor();
  await p.locator("textarea").fill("yes");
  await p.locator("textarea").press("Enter");
  await p.getByText(/Return authorized/).waitFor();
  await p.setViewportSize({ width: 390, height: 844 });
  await p.getByTitle("Inbox").click();
  await p.locator(".row").first().click();
  await p
    .getByText(/Return authorized/)
    .first()
    .waitFor();
  assert(await p.evaluate(() => document.body.scrollWidth <= innerWidth));
  console.log("Passed desktop approval, customer return and mobile inbox");
} finally {
  await browser.close();
}
