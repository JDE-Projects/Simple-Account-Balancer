// ui_drive summary scenario for Simple Account Balancer. The fixture plants
// six months of Groceries spending close to its average. Checks that the
// account and period dropdowns sit side by side, and that the month-by-month
// chart's average line never touches a column amount, in both themes.

export default async function summary(helpers) {
  const { click, evaluate, waitFor, check, screenshot } = helpers;

  await waitFor("typeof api === 'function' && api() && typeof api().get_config === 'function'", 10000);
  await waitFor("document.getElementById('registerWrap').style.display !== 'none'", 10000);

  await click("#tabSummaryBtn");
  await waitFor("document.querySelector('#summaryContent .summary-row') !== null", 10000);

  // a) the two dropdowns sit next to each other on the left.
  const layout = await evaluate(`(() => {
    const period = document.querySelector('#summaryRangeSlot .range-select').getBoundingClientRect();
    const account = document.getElementById('summaryAccountChoice').getBoundingClientRect();
    return { gap: account.left - period.right, topDiff: Math.abs(account.top - period.top) };
  })()`);
  check("the account dropdown sits right beside the period dropdown",
    layout.gap >= 0 && layout.gap <= 24 && layout.topDiff <= 4, JSON.stringify(layout));

  // b) six-month view, open Groceries month by month.
  await evaluate(`(() => {
    const sel = document.querySelector('#summaryRangeSlot .range-select');
    sel.value = 'last_6_months';
    sel.dispatchEvent(new Event('change'));
    return true;
  })()`);
  await waitFor("summaryData && summaryData.period === 'last_6_months'", 10000);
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
