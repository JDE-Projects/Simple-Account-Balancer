// ui_drive scenario for Simple Account Balancer (see
// build-tools/ui_drive/README.md for the helpers and how this is launched).
// Starts from a fresh app (no database, see the repo's ui_drive run notes)
// and drives the real window through the first-run setup, the register, an
// invalid-amount rejection, and a theme round trip confirmed through the
// real Python bridge.
//
// Does not cover autopays, categories, compare-to-bank, export, or backups.
// The rest of the menus have their own scenarios: menu-bar (including a
// stubbed Exit), menu-alt-keys, update-check, readme-missing,
// theme-save-fail, and theme-restore.

// Opens a menu by clicking its name in the menu bar, then clicks one item.
async function chooseMenuItem(click, waitFor, menuKey, itemId) {
  await click(`#menu-${menuKey}`);
  await waitFor(`document.getElementById('menu-dropdown-${menuKey}').classList.contains('open')`, 5000);
  await click(`#menu-dropdown-${menuKey} [data-menu-item='${itemId}']`);
}

function fmtMoney(cents) {
  const neg = cents < 0;
  const abs = Math.abs(cents);
  const s = (abs / 100).toFixed(2).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return (neg ? "-$" : "$") + s;
}

export default async function smoke(helpers) {
  const { click, type, press, evaluate, waitFor, check, screenshot } = helpers;

  // a) the page-to-Python link answers, with the real version.
  await waitFor("typeof api === 'function' && api() && typeof api().get_config === 'function'", 10000);
  const cfg1 = await evaluate("api().get_config()");
  check("get_config answers over the real bridge", !!cfg1 && cfg1.ok === true, JSON.stringify(cfg1));
  const menuNames = await evaluate("Array.from(document.querySelectorAll('#menuBar .mb-item')).map(b => b.textContent).join(',')");
  check("menu bar shows File, Settings, Help in order", menuNames === "File,Settings,Help", menuNames);
  // The first-run screen hides the header's center, so this catches the menu
  // bar sliding into the middle.
  const menuRightGap = await evaluate("Math.round(document.documentElement.clientWidth - document.getElementById('menuBar').getBoundingClientRect().right)");
  check("menu bar sits at the header's right edge on the first-run screen", menuRightGap >= 0 && menuRightGap <= 40, `${menuRightGap}px from the right`);
  const menuItems = await evaluate("JSON.stringify(Object.fromEntries(['file','settings','help'].map(k => [k, Array.from(document.querySelectorAll('#menu-dropdown-' + k + ' .dd-item')).map(i => i.dataset.menuItem)])))");
  check("each menu holds its standard items",
    menuItems === JSON.stringify({file:["backup-restore","export","exit"], settings:["accounts","autopays","theme-dark","theme-light","debug","startup-check"], help:["view-readme","check-updates","about"]}),
    menuItems);
  await chooseMenuItem(click, waitFor, "help", "about");
  await waitFor("document.getElementById('aboutModalScrim').classList.contains('open')", 5000);
  const aboutVersion = await evaluate("document.getElementById('aboutVersion').textContent");
  check("About shows the version get_config returned",
    aboutVersion === "Version " + cfg1.version && /^Version \d+\.\d+\.\d+$/.test(aboutVersion), `${aboutVersion} vs ${cfg1.version}`);
  const aboutLinks = await evaluate("Array.from(document.querySelectorAll('#aboutLinks a')).map(a => a.textContent).join(',')");
  check("About shows the three links", aboutLinks === "Website,GitHub,Buy me a coffee", aboutLinks);
  await screenshot("about");
  await click("#aboutModalClose");
  await waitFor("!document.getElementById('aboutModalScrim').classList.contains('open')", 5000);
  check("starts with no account (fresh app)", cfg1.has_account === false, JSON.stringify(cfg1.has_account));

  // b) first-run setup, filled in by typing.
  await waitFor("document.getElementById('firstrunWrap').style.display !== 'none'", 10000);
  const firstRunRestoreVisible = await evaluate(
    "document.getElementById('fr-restore-btn').offsetParent !== null"
  );
  check("first-run Restore from a backup button is visible", firstRunRestoreVisible);
  await type("#fr-name", "Checking");
  await type("#fr-balance", "500.00");
  // fr-date is a native <input type="date">: type() fills it with real
  // per-character key events, starting from its first segment, the same
  // way a person would type a date that isn't today's default.
  await type("#fr-date", "01152026");
  const dateValue = await evaluate("document.getElementById('fr-date').value");
  check("starting date was typed in", dateValue === "2026-01-15", dateValue);
  await click(".firstrun-wrap .btn.primary");
  const registerShown = await waitFor(
    "document.getElementById('registerWrap').style.display !== 'none'", 10000
  ).then(() => true).catch(() => false);
  check("register appears after setup", registerShown);
  const startingBalanceText = await evaluate("document.getElementById('balanceBig').textContent");
  check("register shows the starting balance", startingBalanceText === fmtMoney(50000), startingBalanceText);
  const cfgAfterCreate = await evaluate("api().get_config()");
  check("account's starting date matches what was typed",
    cfgAfterCreate.account && cfgAfterCreate.account.starting_date === "2026-01-15",
    JSON.stringify(cfgAfterCreate.account && cfgAfterCreate.account.starting_date));

  // c) core workflow: one debit, one credit, through the UI.
  const rowCountBefore = await evaluate("document.querySelectorAll('#registerBody tr').length");

  await type("#f-payee", "Grocery store");
  await type("#f-amount", "40.25");
  await click("#entrySubmitBtn");
  await waitFor(`document.querySelectorAll('#registerBody tr').length === ${rowCountBefore + 1}`, 10000);

  await click("#dirSeg .deposit");
  await type("#f-payee", "Paycheck");
  await type("#f-amount", "125.50");
  await click("#entrySubmitBtn");
  await waitFor(`document.querySelectorAll('#registerBody tr').length === ${rowCountBefore + 2}`, 10000);

  const expectedBalanceCents = 50000 - 4025 + 12550;
  const balanceAfterTx = await evaluate("document.getElementById('balanceBig').textContent");
  check("running balance reflects both transactions", balanceAfterTx === fmtMoney(expectedBalanceCents),
    `${balanceAfterTx} vs ${fmtMoney(expectedBalanceCents)}`);

  // d) error path: an invalid amount is refused, nothing saved.
  await click("#dirSeg .withdraw");
  const rowCountBeforeBad = await evaluate("document.querySelectorAll('#registerBody tr').length");
  await type("#f-payee", "Bad amount");
  await type("#f-amount", "not a number");
  await click("#entrySubmitBtn");
  const errShown = await waitFor("document.getElementById('entry-err').textContent.trim().length > 0", 5000)
    .then(() => true).catch(() => false);
  const errText = await evaluate("document.getElementById('entry-err').textContent");
  check("an invalid amount is refused with a plain-language message", errShown && !/errno|exception|traceback/i.test(errText),
    errText);
  const rowCountAfterBad = await evaluate("document.querySelectorAll('#registerBody tr').length");
  check("nothing was saved for the invalid amount", rowCountAfterBad === rowCountBeforeBad,
    `${rowCountBeforeBad} -> ${rowCountAfterBad}`);

  // Starting an edit is a different action, so the rejected entry's message
  // goes away; it must not come back when the edit is cancelled either.
  await click("#registerBody tr:first-child button[title='Edit']");
  await waitFor("document.getElementById('entryForm').classList.contains('editing')", 5000);
  const errAfterEdit = await evaluate("document.getElementById('entry-err').textContent");
  check("the invalid-amount message clears when an edit starts", errAfterEdit === "", errAfterEdit);
  await click("#entryCancelBtn");
  await waitFor("!document.getElementById('entryForm').classList.contains('editing')", 5000);

  // The same message clears when the form is reset by cancelling an edit.
  await type("#f-payee", "Bad amount");
  await type("#f-amount", "not a number");
  await click("#entrySubmitBtn");
  await waitFor("document.getElementById('entry-err').textContent.trim().length > 0", 5000);
  await click("#registerBody tr:first-child button[title='Edit']");
  await waitFor("document.getElementById('entryForm').classList.contains('editing')", 5000);
  await click("#entryCancelBtn");
  await waitFor("!document.getElementById('entryForm').classList.contains('editing')", 5000);
  const errAfterCancel = await evaluate("document.getElementById('entry-err').textContent");
  check("no entry message is left after cancelling an edit", errAfterCancel === "", errAfterCancel);
  await type("#f-amount", "");

  // e) theme round trip, screenshot of each, confirmed saved through Python.
  const startLight = await evaluate("document.body.classList.contains('light')");
  await chooseMenuItem(click, waitFor, "settings", startLight ? "theme-dark" : "theme-light");
  await waitFor(`document.body.classList.contains('light') === ${!startLight}`, 5000);
  const afterFirstToggle = await evaluate("document.body.classList.contains('light')");
  check("theme toggled to the other theme", afterFirstToggle === !startLight, String(afterFirstToggle));
  await screenshot(afterFirstToggle ? "theme-light" : "theme-dark");
  const cfgAfterFirstToggle = await evaluate("api().get_config()");
  check("theme change after the first toggle was saved through Python",
    cfgAfterFirstToggle.theme === (afterFirstToggle ? "light" : "dark"), JSON.stringify(cfgAfterFirstToggle.theme));

  await chooseMenuItem(click, waitFor, "settings", startLight ? "theme-light" : "theme-dark");
  await waitFor(`document.body.classList.contains('light') === ${startLight}`, 5000);
  const afterSecondToggle = await evaluate("document.body.classList.contains('light')");
  check("theme toggled back to the starting theme", afterSecondToggle === startLight, String(afterSecondToggle));
  await screenshot(afterSecondToggle ? "theme-light" : "theme-dark");
  const cfgAfterSecondToggle = await evaluate("api().get_config()");
  check("theme change after the second toggle was saved through Python",
    cfgAfterSecondToggle.theme === (afterSecondToggle ? "light" : "dark"), JSON.stringify(cfgAfterSecondToggle.theme));

  // e2) the startup update check setting turns off and back on, saved
  // through Python.
  await chooseMenuItem(click, waitFor, "settings", "startup-check");
  await waitFor("STATE.startupUpdateCheck === false", 5000);
  const cfgStartupOff = await evaluate("api().get_config()");
  check("turning off the startup update check is saved through Python",
    cfgStartupOff.startup_update_check === false, JSON.stringify(cfgStartupOff.startup_update_check));
  await chooseMenuItem(click, waitFor, "settings", "startup-check");
  await waitFor("STATE.startupUpdateCheck === true", 5000);
  const cfgStartupOn = await evaluate("api().get_config()");
  check("turning the startup update check back on is saved through Python",
    cfgStartupOn.startup_update_check === true, JSON.stringify(cfgStartupOn.startup_update_check));

  // e3) Settings menu open, for the look of the dropdown.
  await click("#menu-settings");
  await waitFor("document.getElementById('menu-dropdown-settings').classList.contains('open')", 5000);
  await screenshot("settings-menu");
  await press("Escape");
  await waitFor("!document.getElementById('menu-dropdown-settings').classList.contains('open')", 5000);

  // f) File > Backup & Restore offers Save a backup. Not clicked: it opens the native
  // save dialog, which the driver can't reach.
  await click("#menu-file");
  await click('[data-menu-item="backup-restore"]');
  await waitFor("document.getElementById('bk-save-btn').offsetParent !== null", 5000);
  const saveBackupReady = await evaluate(
    "!document.getElementById('bk-save-btn').disabled && typeof api().save_backup_copy === 'function'"
  );
  check("Save backup button is shown, enabled, and wired to Python", saveBackupReady);
  await screenshot("backup-window");
  await evaluate("closeBackupRestoreModal()");

  await click("#menu-settings");
  await click('[data-menu-item="accounts"]');
  const accountsHasNoBackupOrRestore = await evaluate(
    "!document.querySelector('#accountsModalScrim [id^=\\\"bk-\\\"], #accountsModalScrim [id^=\\\"restore\\\"]')"
  );
  check("Accounts contains no Backup or Restore controls", accountsHasNoBackupOrRestore);
  await evaluate("closeAccountsModal()");

  // g) no error notice left on screen at the end.
  const errorNoticeHidden = await evaluate("document.getElementById('errorNotice').style.display === 'none'");
  check("no error notice left on screen", errorNoticeHidden);
}
