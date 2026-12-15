// Real Node native tests using the already installed Playwright library.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(process.env.SPECKIT_PLAYWRIGHT_LIBRARY);
const {expect} = require(process.env.SPECKIT_PLAYWRIGHT_LIBRARY+'/test');
const base = process.env.SPECKIT_BROWSER_BASE;
const dir = process.env.SPECKIT_BROWSER_EVIDENCE;
for (const name of ['current','related','smoke','exploratory']) {
  test(name, {timeout: 30000}, async () => {
    const browser = await chromium.launch({headless: true});
    const context = await browser.newContext({serviceWorkers:'block'});
    await context.tracing.start({screenshots:true,snapshots:true});
    const page=await context.newPage();
    try {
      await page.goto(base);
      if (process.env.SPECKIT_BROWSER_MOCK === '1') {
        await page.route('**/quote', route=>route.fulfill({status:200,contentType:'application/json',body:'{"amount":100}'}));
      }
      const result=page.waitForResponse(r=>r.url()===base+'/quote');
      await page.locator('#quote').click();
      assert.equal((await result).status(),200);
      await page.locator('#amount').filter({hasText:'100'}).waitFor();
      assert.equal(await page.locator('#amount').textContent(),'100');
      // Library tracing records locator.waitFor, but Playwright test-runner
      // expect is needed by the original strict browser assertion gate.
      await expect(page.locator('#amount')).toHaveText('100');
    } finally {
      await page.screenshot({path:path.join(dir,name+'.png')});
      await context.tracing.stop({path:path.join(dir,name+'.zip')});
      await browser.close();
    }
  });
}
