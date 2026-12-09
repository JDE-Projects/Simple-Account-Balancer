// ui_drive summary scenario for Simple Account Balancer. The fixture plants
// six months of Groceries and Gas spending and one Groceries deposit. Checks
// that only the period dropdown remains, the biggest category opens selected
// with its chart showing, the hover box appears on pie slices only, a slice
// click selects its category without an outline, deposits do not reduce
// category spending, and the month-by-month chart's average line never
// touches a column amount, in both themes. The driver cannot click an exact
// point on the ring, so slice clicks and hovers are dispatched as events and
// the outline check reads the slice's focus style.

export default async function summary(helpers) {
  const { click, evaluate, waitFor, check, screenshot } = helpers;

  await waitFor("typeof api === 'function' && api() && typeof api().get_config === 'function'", 10000);
  await waitFor("document.getElementById('registerWrap').style.display !== 'none'", 10000);

  await click("#tabSummaryBtn");
  await waitFor("document.querySelector('#summaryContent .summary-row') !== null", 10000);

  // a) the header account is the only account selection; the period control remains.
  const controls = await evaluate(`({
    hasAccountChoice: document.getElementById('summaryAccountChoice') !== null,
    hasPeriodChoice: document.querySelector('#summaryRangeSlot .range-select') !== null
  })`);
  check("the summary has no account dropdown and keeps the period dropdown",
    !controls.hasAccountChoice && controls.hasPeriodChoice, JSON.stringify(controls));

  // b) the biggest category opens selected, with its row marked and its chart drawn.
  await waitFor("document.querySelectorAll('#summaryMonths .summary-col-amount').length === 6", 10000);
  const opened = await evaluate(`({
    first: summaryData.slices[0].key,
    selected: summarySelectedKey,
    marked: Array.from(document.querySelectorAll('#summaryContent .summary-row.selected')).map(row => row.dataset.summaryKey)
  })`);
  check("the biggest category opens selected with its row marked",
    opened.first === 'cat:groceries' && opened.selected === opened.first && opened.marked.join() === opened.first, JSON.stringify(opened));

  // c) hover box on slices only.
  const rowHover = await evaluate(`(() => {
    const row = document.querySelector(".summary-row[data-summary-key='cat:groceries']");
    row.dispatchEvent(new MouseEvent('mouseenter', { clientX: 20, clientY: 20 }));
    const tip = document.getElementById('summaryTooltip');
    return { shown: !!tip && tip.style.display === 'block' };
  })()`);
  check("hovering a list row shows no hover box", !rowHover.shown, JSON.stringify(rowHover));
  const sliceHover = await evaluate(`(() => {
    const slice = document.querySelector(".summary-slice[data-summary-key='cat:groceries']");
    slice.dispatchEvent(new MouseEvent('mouseenter', { clientX: 20, clientY: 20 }));
    const tip = document.getElementById('summaryTooltip');
    const result = { shown: !!tip && tip.style.display === 'block', text: tip ? tip.textContent : '' };
    slice.dispatchEvent(new MouseEvent('mouseleave'));
    return result;
  })()`);
  check("hovering a slice shows its name, amount, and percent",
    sliceHover.shown && sliceHover.text.includes('Groceries') && sliceHover.text.includes('%') && !sliceHover.text.includes('Refunds'),
    JSON.stringify(sliceHover));

  // d) a slice click selects its category; a pressed slice keeps focus off it,
  // and a focused slice draws no outline.
  const sliceClick = await evaluate(`(() => {
    const slice = document.querySelector(".summary-slice[data-summary-key='cat:gas']");
    const down = new MouseEvent('mousedown', { cancelable: true });
    slice.dispatchEvent(down);
    slice.dispatchEvent(new MouseEvent('click'));
    slice.focus();
    const style = getComputedStyle(slice);
    return {
      selected: summarySelectedKey,
      marked: Array.from(document.querySelectorAll('#summaryContent .summary-row.selected')).map(row => row.dataset.summaryKey).join(),
      pressBlocked: down.defaultPrevented,
      focused: document.activeElement === slice,
      outline: style.outlineStyle
    };
  })()`);
  check("clicking a slice selects that category and marks its row",
    sliceClick.selected === 'cat:gas' && sliceClick.marked === 'cat:gas', JSON.stringify(sliceClick));
  check("pressing a slice keeps focus off it, so no outline is drawn",
    sliceClick.pressBlocked && (!sliceClick.focused || sliceClick.outline === 'none'), JSON.stringify(sliceClick));

  // e) six-month view, open Groceries month by month.
  await evaluate(`(() => {
    const sel = document.querySelector('#summaryRangeSlot .range-select');
    sel.value = 'last_6_months';
    sel.dispatchEvent(new Event('change'));
    return true;
  })()`);
  await waitFor("summaryData && summaryData.period === 'last_6_months'", 10000);
  const groceries = await evaluate(`(() => {
    const entry = summaryData.slices.find(slice => slice.key === 'cat:groceries');
    const row = document.querySelector(".summary-row[data-summary-key='cat:groceries'] .summary-amount");
    return { amount: entry && entry.amount_cents, rowAmount: row && row.textContent };
  })()`);
  check("the Groceries row excludes the deposit from spending",
    groceries.amount === 148565 && groceries.rowAmount === '$1,485.65', JSON.stringify(groceries));
  const latestGroceries = await evaluate(`summaryData.slices.find(slice => slice.key === 'cat:groceries').monthly_cents.at(-1)`);
  check("the latest Groceries month excludes the deposit", latestGroceries === 30600, String(latestGroceries));
  await click(".summary-row[data-summary-key='cat:groceries']");
  await waitFor("document.querySelectorAll('#summaryMonths .summary-col-amount').length === 6", 10000);

  const clearance = () => evaluate(`(() => {
    const svg = document.querySelector('#summaryMonths svg');
    const line = svg.querySelector('line[mask]');
    const lineY = Number(line.getAttribute('y1'));
    const half = 1.5;
    const gaps = Array.from(svg.querySelectorAll('mask rect[fill="black"]')).map(r => ({
      x: Number(r.getAttribute('x')), y: Number(r.getAttribute('y')),
      w: Number(r.getAttribute('width')), h: Number(r.getAttribute('height')) }));
    const labels = Array.from(svg.querySelectorAll('.summary-col-amount')).map(t => t.getBBox());
    const crossing = labels.filter(b => lineY + half >= b.y - 2 && lineY - half <= b.y + b.height + 2);
    const uncovered = crossing.filter(b => !gaps.some(g =>
      g.x <= b.x - 2 && g.x + g.w >= b.x + b.width + 2 && g.y <= lineY - half && g.y + g.h >= lineY + half));
    return { crossing: crossing.length, uncovered: uncovered.length, gaps: gaps.length };
  })()`);

  const dark = await clearance();
  check("the average line runs through at least one amount's space (test is meaningful)", dark.crossing >= 1, JSON.stringify(dark));
  check("every amount the average line would cross has a gap cut around it (dark)", dark.uncovered === 0, JSON.stringify(dark));
  await evaluate("document.getElementById('summaryMonths').scrollIntoView(); true");
  await screenshot("summary-months-dark");

  await evaluate("applyTheme('light'); true");
  const light = await clearance();
  check("every amount the average line would cross has a gap cut around it (light)", light.uncovered === 0, JSON.stringify(light));
  await screenshot("summary-months-light");
  await evaluate("applyTheme('dark'); true");
}
