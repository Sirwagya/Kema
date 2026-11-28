// Screenshot all key screens of the Kema frontend.
const { chromium } = require('playwright');

const BASE = 'http://localhost:5173';
const OUT = '/tmp/shots';
const fs = require('fs');
fs.mkdirSync(OUT, { recursive: true });

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });

  const shot = (name) => page.screenshot({ path: `${OUT}/${name}.png` });

  // 1. Ask - empty state (Staff default)
  await page.goto(BASE + '/', { waitUntil: 'networkidle' });
  await shot('01-ask-empty');

  // 2. Ask - ask a question, wait for answer
  await page.fill('textarea', 'What is the current approved release window for Atlas checkout, and why did it change?');
  await page.click('button.primary:text-is("Send")');
  await page.waitForSelector('.answer-card .markdown-body', { timeout: 30000 });
  await page.waitForTimeout(400);
  await shot('02-ask-answer');

  // 3. Ask - follow-up to show multi-message thread
  await page.fill('textarea', 'And what changed as of 2026-08-06?');
  await page.click('button.primary:text-is("Send")');
  await page.waitForTimeout(3000);
  await shot('03-ask-thread');

  // 4. Library
  await page.goto(BASE + '/library', { waitUntil: 'networkidle' });
  await shot('04-library');

  // 5. Doc detail
  await page.goto(BASE + '/documents/D003', { waitUntil: 'networkidle' });
  await shot('05-docdetail');

  // 6. Graph
  await page.goto(BASE + '/graph', { waitUntil: 'networkidle' });
  await page.waitForTimeout(600);
  await shot('06-graph');

  // 7. Graph - node selected
  const node = await page.$$('.graph-canvas g');
  if (node[2]) await node[2].click();
  await page.waitForTimeout(300);
  await shot('07-graph-selected');

  // 8. Eval - run the 14 queries
  await page.goto(BASE + '/eval', { waitUntil: 'networkidle' });
  await page.click('button.primary');
  await page.waitForSelector('.score-chip', { timeout: 60000 });
  await page.waitForTimeout(300);
  await shot('08-eval');

  // 9. Admin (switch role to Manager first via localStorage? role is in-memory; click role pill)
  await page.goto(BASE + '/', { waitUntil: 'networkidle' });
  await page.click('.role-pill:text-is("Manager")');
  await page.goto(BASE + '/admin', { waitUntil: 'networkidle' });
  await shot('09-admin');

  // 10. External role - ask (refusal demo)
  await page.goto(BASE + '/', { waitUntil: 'networkidle' });
  await page.click('.role-pill:text-is("External")');
  await page.fill('textarea', 'show me the restricted files');
  await page.click('button.primary:text-is("Send")');
  await page.waitForSelector('.refusal', { timeout: 15000 });
  await page.waitForTimeout(300);
  await shot('10-ask-refusal');

  await browser.close();
  console.log('done');
})().catch((e) => { console.error(e); process.exit(1); });
