// Android launcher icons and launch screens, drawn from tools/rr-icon.svg and tools/rr-mark.svg.
// Needs Playwright with Chromium. Run from the project folder: node tools/make_android_icons.js
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const BLACK = '#141416';
const RES = 'android/app/src/main/res';
const inner = (file) => fs.readFileSync(file, 'utf8').replace(/<!--[\s\S]*?-->\s*/, '').replace(/^<svg[^>]*>/, '').replace(/<\/svg>\s*$/, '');
const ICON = inner('tools/rr-icon.svg');
const MARK = inner('tools/rr-mark.svg');
const DENSITIES = { mdpi: 48, hdpi: 72, xhdpi: 96, xxhdpi: 144, xxxhdpi: 192 };

function svg(size, body, viewBox = '0 0 100 100') {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="${viewBox}">${body}</svg>`;
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  async function shoot(out, w, h, html, background = 'transparent') {
    await page.setViewportSize({ width: w, height: h });
    await page.setContent(`<!doctype html><html><body style="margin:0;width:${w}px;height:${h}px;background:${background};display:flex;align-items:center;justify-content:center;overflow:hidden">${html}</body></html>`);
    await page.screenshot({ path: out, omitBackground: background === 'transparent' });
  }
  for (const [dens, px] of Object.entries(DENSITIES)) {
    const dir = path.join(RES, `mipmap-${dens}`);
    // older Android: square icon with rounded corners, and a round one
    await shoot(path.join(dir, 'ic_launcher.png'), px, px,
      `<div style="width:${px}px;height:${px}px;border-radius:${px * 0.18}px;overflow:hidden">${svg(px, ICON)}</div>`);
    await shoot(path.join(dir, 'ic_launcher_round.png'), px, px,
      `<div style="width:${px}px;height:${px}px;border-radius:50%;overflow:hidden">${svg(px, `<rect width="100" height="100" fill="${BLACK}"/><g transform="translate(5 5) scale(.9)">${MARK}</g>`)}</div>`);
    // Android 8 and later: the mark alone on a 108 grid, kept inside the safe zone; the black comes from the background colour
    const fg = Math.round(px * 108 / 48);
    await shoot(path.join(dir, 'ic_launcher_foreground.png'), fg, fg, svg(fg, `<g transform="translate(20 20) scale(.68)">${MARK}</g>`, '0 0 108 108'));
  }
  // launch screens for older Android: the mark on black
  const sizeOf = (file) => { const b = fs.readFileSync(file); return [b.readUInt32BE(16), b.readUInt32BE(20)]; };
  for (const dir of fs.readdirSync(RES).filter((d) => d.startsWith('drawable'))) {
    const file = path.join(RES, dir, 'splash.png');
    if (!fs.existsSync(file)) continue;
    const [w, h] = sizeOf(file);
    const s = Math.round(Math.min(w, h) * 0.4);
    await shoot(file, w, h, svg(s, MARK), BLACK);
  }
  await browser.close();
  console.log('android icons and launch screens written');
})();
