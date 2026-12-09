// ui_drive scenario: keyboard focus rings and account-switcher roving focus.
export default async function focusRing(helpers) {
  const { click, press, evaluate, waitFor, check, fixture, screenshot } = helpers;
  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  const open = id => `document.getElementById('${id}').classList.contains('open')`;
  const focused = selector => evaluate(`document.activeElement === document.querySelector(${JSON.stringify(selector)})`);
  const accountRows = () => evaluate("JSON.stringify([...document.querySelectorAll('#acctMenu .acct-menu-item')].map(row => ({id:row.dataset.id || null,name:row.textContent.trim()})))");
  // A Tab press first puts the page in keyboard mode, so focus moved by
  // script afterward still counts as keyboard focus (:focus-visible). A
  // mouse click in between would switch it back.
  const accentRing = async (selector, tabFirst = true) => {
    if (tabFirst) await press("Tab");
    await evaluate(`document.querySelector(${JSON.stringify(selector)}).focus(); true`);
    await pause(250);
    return evaluate(`(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      const cs = getComputedStyle(el);
      const probe = document.createElement('span');
      probe.style.color = 'var(--accent)';
      document.body.appendChild(probe);
      const accent = getComputedStyle(probe).color;
      probe.remove();
      return {focused:document.activeElement===el, visible:el.matches(':focus-visible'), style:cs.outlineStyle,
        width:cs.outlineWidth, color:cs.outlineColor, accent};
    })()`);
  };
  const hasAccentRing = ring => ring.focused && ring.visible && ring.style === "solid"
    && parseFloat(ring.width) >= 1.5 && ring.color === ring.accent;
  const setTheme = async theme => {
    await evaluate(`selectTheme(${JSON.stringify(theme)}); true`);
    await waitFor(`document.body.classList.contains('light') === ${theme === 'light'}`, 5000);
  };

  await waitFor("typeof api === 'function' && api() && typeof api().get_config === 'function'", 10000);
  await waitFor("document.getElementById('registerWrap').style.display !== 'none'", 10000);

  for (const [view, forbidden] of [["register", "#tableWrap"], ["compare", "#compareTableWrap"]]) {
    if (view === "compare") await click("#tabCompareBtn");
    else await click("#tabRegisterBtn");
    await waitFor(`document.getElementById('${view === 'register' ? 'registerWrap' : 'compareWrap'}').style.display !== 'none'`, 5000);
    await evaluate("document.body.focus(); true");
    const stops = [];
    for (let number = 0; number < 30; number++) {
      await press("Tab");
      stops.push(await evaluate("document.activeElement.id ? '#' + document.activeElement.id : document.activeElement.className"));
    }
    check(`30 Tab stops on ${view} skip ${forbidden}`, !stops.includes(forbidden), stops.join(" "));
  }
  await click("#tabRegisterBtn");

  for (const theme of ["dark", "light"]) {
    await setTheme(theme);
    const toolbar = await accentRing("#tabActions .btn");
    check(`${theme}: toolbar button shows the accent ring`, hasAccentRing(toolbar), JSON.stringify(toolbar));
    await screenshot(`${theme}-toolbar-button`, 50);

    await click("#tabActions .btn");
    await waitFor(open("autopayModalScrim"), 5000);
    await evaluate("openAddAutopayForm(); true");
    await waitFor("document.getElementById('apScreenForm').style.display === 'block'", 5000);
    const variable = await accentRing("#ap-variable");
    check(`${theme}: Autopay Variable amount shows the accent ring`, hasAccentRing(variable), JSON.stringify(variable));
    await screenshot(`${theme}-autopay-checkbox`, 50);
    await evaluate("closeAutopayModal(); true");

    await click("#tabCompareBtn");
    await waitFor("document.querySelector('.compare-check') !== null", 5000);
    const compare = await accentRing(".compare-check");
    check(`${theme}: Compare checkbox shows the accent ring`, hasAccentRing(compare), JSON.stringify(compare));
    await screenshot(`${theme}-compare-checkbox`, 50);
    await click("#tabRegisterBtn");
    const field = await accentRing(".toolbar-search input");
    const fieldStyle = await evaluate(`(() => { const cs=getComputedStyle(document.querySelector('.toolbar-search input')); const probe=document.createElement('span'); probe.style.color='var(--accent)'; document.body.appendChild(probe); const accent=getComputedStyle(probe).color; probe.remove(); return {outline:cs.outlineStyle,border:cs.borderColor,accent}; })()`);
    check(`${theme}: keyboard-focused search field keeps accent border and no outline`, field.focused && field.visible && fieldStyle.outline === "none" && fieldStyle.border === fieldStyle.accent, JSON.stringify(fieldStyle));
    await screenshot(`${theme}-search-field`, 50);

    await click("#menu-settings");
    await press("ArrowDown");
    const offset = await evaluate("getComputedStyle(document.querySelector('.dd-item:focus')).outlineOffset");
    check(`${theme}: menu item keeps its -2px outline offset`, offset === "-2px", offset);
    await screenshot(`${theme}-menu-item`, 50);
    await press("Escape");
    await click("#tabRegisterBtn");
  }

  await evaluate("document.getElementById('acctTrigger').focus(); true");
  await press(" ");
  await waitFor(open("acctMenu"), 5000);
  check("Space opens the account dropdown", await evaluate(open("acctMenu")), "");
  const firstRows = JSON.parse(await accountRows());
  const activeIndex = firstRows.findIndex(row => Number(row.id) === fixture.active_account.id);
  check("Account dropdown opens focused on the active account", await focused(`#acctMenu [data-id=\"${fixture.active_account.id}\"]`), JSON.stringify(firstRows));
  await press("ArrowDown");
  // The dropdown lists accounts by name, so the row after the active one is
  // read from the rendered order, not assumed.
  const nextRow = firstRows[activeIndex + 1];
  const nextSelector = nextRow.id ? `#acctMenu [data-id="${nextRow.id}"]` : "#acctMenu .acct-menu-item:last-child";
  check("ArrowDown from the active account moves to the next row", await focused(nextSelector), await evaluate("document.activeElement.textContent.trim()"));
  await press("ArrowUp");
  for (let number = 0; number < activeIndex; number++) await press("ArrowUp");
  await press("ArrowUp");
  check("ArrowUp at the first row stays on the first row", await focused("#acctMenu .acct-menu-item:first-child"), await evaluate("document.activeElement.textContent.trim()"));
  await press("ArrowDown");
  check("ArrowDown moves to the next account row", await focused("#acctMenu .acct-menu-item:nth-child(2)"), await evaluate("document.activeElement.textContent.trim()"));
  for (let number = 0; number < firstRows.length + 2; number++) await press("ArrowDown");
  check("ArrowDown reaches and clamps on Manage accounts", await focused("#acctMenu .acct-menu-item:last-child") && await evaluate("document.activeElement.textContent.trim() === 'Manage accounts'"), await evaluate("document.activeElement.textContent.trim()"));
  await press("ArrowDown");
  check("ArrowDown remains on Manage accounts at the end", await focused("#acctMenu .acct-menu-item:last-child"), await evaluate("document.activeElement.textContent.trim()"));

  await press("Escape");
  await evaluate("document.getElementById('acctTrigger').focus(); true");
  await press("Enter");
  await waitFor(open("acctMenu"), 5000);
  for (let number = 0; number < Math.max(1, activeIndex - 1); number++) await press("ArrowUp");
  await press("Enter");
  await waitFor("!document.getElementById('acctMenu').classList.contains('open')", 5000);
  await waitFor(`STATE.account.id !== ${fixture.active_account.id}`, 5000);
  check("Picking a different account closes the dropdown and returns focus to its trigger", await focused("#acctTrigger") && await evaluate(`STATE.account.id !== ${fixture.active_account.id}`), await evaluate("JSON.stringify({id:STATE.account.id,focus:document.activeElement.id})"));

  await press("Enter");
  await waitFor(open("acctMenu"), 5000);
  await press("Escape");
  check("Escape closes the dropdown and returns focus to its trigger", await focused("#acctTrigger") && await evaluate("!document.getElementById('acctMenu').classList.contains('open')"), await evaluate("document.activeElement.id"));

  await press("Enter");
  await waitFor(open("acctMenu"), 5000);
  await press("Tab");
  check("Tab closes the dropdown and moves on to the menu bar", await evaluate("!document.getElementById('acctMenu').classList.contains('open') && !!document.activeElement.closest('#menuBar')"), await evaluate("document.activeElement.id || document.activeElement.className"));
  await evaluate("document.getElementById('acctTrigger').focus(); true");
  await press("Enter");
  await waitFor(open("acctMenu"), 5000);
  await press("Shift+Tab");
  check("Shift+Tab closes the dropdown and returns focus to its trigger", await focused("#acctTrigger") && await evaluate("!document.getElementById('acctMenu').classList.contains('open')"), await evaluate("document.activeElement.id || document.activeElement.className"));

  await evaluate("document.getElementById('acctTrigger').focus(); true");
  await press("Enter");
  await waitFor(open("acctMenu"), 5000);
  for (let number = 0; number < fixture.accounts.length + 1; number++) await press("ArrowDown");
  // Space here, Enter for the account pick above: both keys pick a row.
  await press(" ");
  await waitFor(open("accountsModalScrim"), 5000);
  check("Manage accounts closes the dropdown and focuses the first Accounts row", await evaluate("!document.getElementById('acctMenu').classList.contains('open') && document.activeElement === document.querySelector('#accountsList .acct-menu-item')"), await evaluate("document.activeElement.textContent.trim()"));
  await click("#accountsCloseBtn");

  await evaluate("document.getElementById('acctTrigger').focus(); true");
  await press("Enter");
  await waitFor(open("acctMenu"), 5000);
  await evaluate("document.body.dispatchEvent(new MouseEvent('mousedown', {bubbles:true})); true");
  check("Mouse down outside closes the dropdown", await evaluate("!document.getElementById('acctMenu').classList.contains('open')"), "");

  for (const theme of ["dark", "light"]) {
    await setTheme(theme);
    await evaluate("document.getElementById('acctTrigger').focus(); true");
    await press("Enter");
    await waitFor(open("acctMenu"), 5000);
    // The menu was opened from the keyboard, so the page is already in keyboard
    // mode; a Tab press here would close the dropdown.
    const row = await accentRing("#acctMenu .acct-menu-item", false);
    check(`${theme}: keyboard-focused account row shows the accent ring`, hasAccentRing(row), JSON.stringify(row));
    await screenshot(`${theme}-account-row`, 50);
    await press("Escape");
  }
}
