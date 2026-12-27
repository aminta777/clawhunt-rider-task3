// Real-browser screenshot for ClawHunt 1806 criterion 6 (page watermark).
// Loads the workbench in Chromium, waits for the candidate table and for
// the personal-watermark overlay (GET /api/v1/me/watermark), then takes:
//   - 1806-watermark.png        full viewport, 1440x900
//   - 1806-watermark-detail.png clipped region over the table area, so the
//     faint tiled watermark text can be read at native resolution
// Run:  node scripts/screenshots.mjs   (from web/; API + vite preview must
// already be running on 127.0.0.1:8000 / 127.0.0.1:4173)
// Output: ../../docs/screenshots/1806-*.png  + a JSON summary on stdout.
import { chromium } from 'playwright'
import { mkdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const BASE = 'http://127.0.0.1:4173'
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')
const OUT = resolve(ROOT, 'docs', 'screenshots')
mkdirSync(OUT, { recursive: true })

const browser = await chromium.launch()
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  deviceScaleFactor: 2,
})
const page = await context.newPage()

// Capture what the watermark endpoint actually returns.
let wmApi = null
page.on('response', async (res) => {
  if (res.url().includes('/api/v1/me/watermark')) {
    try { wmApi = await res.json() } catch { /* ignore */ }
  }
})

await page.goto(BASE)
await page.getByText('我的候选人').first().waitFor()
await page.locator('.ant-table-row').first().waitFor({ timeout: 15000 })
await page.waitForTimeout(1500) // let the watermark fetch + render settle

const wm = await page.evaluate(() => {
  const overlay = document.querySelector('div[aria-hidden="true"]')
  if (!overlay) return { present: false }
  const spans = [...overlay.querySelectorAll('span')]
  const cs = spans.length ? getComputedStyle(spans[0]) : null
  const r = overlay.getBoundingClientRect()
  return {
    present: true,
    tileCount: spans.length,
    text: spans.length ? spans[0].textContent : null,
    distinctTexts: [...new Set(spans.map((s) => s.textContent))],
    color: cs ? cs.color : null,
    fontSize: cs ? cs.fontSize : null,
    fontWeight: cs ? cs.fontWeight : null,
    overlayRect: { x: r.x, y: r.y, width: r.width, height: r.height },
    overlayZIndex: getComputedStyle(overlay).zIndex,
    overlayPointerEvents: getComputedStyle(overlay).pointerEvents,
  }
})

await page.screenshot({ path: resolve(OUT, '1806-watermark.png') })
await page.screenshot({
  path: resolve(OUT, '1806-watermark-detail.png'),
  clip: { x: 180, y: 300, width: 1080, height: 420 },
})
await browser.close()

const result = { wmApi, ...wm, files: ['docs/screenshots/1806-watermark.png', 'docs/screenshots/1806-watermark-detail.png'] }
console.log(JSON.stringify(result, null, 2))
if (!wm.present || wm.tileCount === 0) {
  console.error('FAIL: watermark overlay did not render')
  process.exit(1)
}
console.log(`OK: watermark overlay rendered (${wm.tileCount} tiles, "${wm.text}")`)
