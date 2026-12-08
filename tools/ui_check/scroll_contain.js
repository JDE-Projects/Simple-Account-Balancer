// ui_drive scroll-contain scenario for Simple Account Balancer. The fixture
// plants enough rows in the last 90 days that the register list scrolls.
// Checks that every scroll area keeps the wheel to itself at its edges
// (overscroll-behavior: contain), and that the list still scrolls to its
// bottom and back. Scripted wheel input does not reproduce the stuck-wheel
// fault this guards against, so the real-mouse check stays manual.

export default async function scrollContain(helpers) {
  const { click, press, evaluate, waitFor, check, screenshot, fixture } = helpers;

  await waitFor("typeof api === 'function' && api() && typeof api().get_config === 'function'", 10000);
  await waitFor("document.getElementById('registerWrap').style.display !== 'none'", 10000);

  // Register opens on Last 30 Days; choices run 7, 14, 30, 90, Custom.
  await click("#rangeControlSlot .range-select");
  await press("ArrowDown");
  await press("Enter");
  const range = await evaluate("document.querySelector('#rangeControlSlot .range-select').value");
  check("range dropdown moved to Last 90 Days", range === "90", range);
  await waitFor(`document.querySelectorAll('#registerBody tr[data-id]').length === ${fixture.rows}`, 8000)
    .catch(() => {});
  const shown = await evaluate("document.querySelectorAll('#registerBody tr[data-id]').length");
  check("register shows every planted row", shown === fixture.rows, `want ${fixture.rows}, got ${shown}`);

  // Every element on the page, including html and body, uses contain.
  const loose = JSON.parse(await evaluate(`JSON.stringify(
    [document.documentElement, ...document.querySelectorAll('*')]
      .filter(el => getComputedStyle(el).overscrollBehaviorY !== 'contain'
                 || getComputedStyle(el).overscrollBehaviorX !== 'contain')
      .slice(0, 5)
      .map(el => el.tagName + (el.id ? '#' + el.id : '') + (el.className ? '.' + String(el.className).split(' ')[0] : '')))`));
  check("every element keeps the wheel inside it (overscroll-behavior: contain)", loose.length === 0,
    `not contained: ${loose.join(", ")}`);

  const overflows = await evaluate(
    "(() => { const w = document.getElementById('tableWrap'); return w.scrollHeight > w.clientHeight + 50; })()");
  check("register list is long enough to scroll", overflows === true, String(overflows));

  // Scroll to the bottom, then reverse back up.
  const bottom = JSON.parse(await evaluate(`(() => {
    const w = document.getElementById('tableWrap');
    w.scrollTop = w.scrollHeight;
    return JSON.stringify({ top: w.scrollTop, max: w.scrollHeight - w.clientHeight });
  })()`));
  check("register list reaches its bottom", Math.abs(bottom.top - bottom.max) <= 1, JSON.stringify(bottom));
  await screenshot("register-bottom");
  const back = await evaluate(`(() => {
    const w = document.getElementById('tableWrap');
    w.scrollTop = w.scrollTop - 200;
    return w.scrollTop;
  })()`);
  check("register list scrolls back up from the bottom", back < bottom.top, `${bottom.top} -> ${back}`);
  const top = await evaluate("(() => { const w = document.getElementById('tableWrap'); w.scrollTop = 0; return w.scrollTop; })()");
  check("register list reaches its top", top === 0, String(top));
}
