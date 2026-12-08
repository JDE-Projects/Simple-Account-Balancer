// Checks menu keyboard navigation, Alt shortcuts, menu screenshots, and a
// safely stubbed File > Exit call without closing Simple Account Balancer.

export default async function menuBar(helpers) {
  const { click, press, evaluate, waitFor, check, screenshot } = helpers;
  const opened = key => `document.getElementById('menu-dropdown-${key}').classList.contains('open')`;
  const focused = () => evaluate("document.activeElement && (document.activeElement.id || document.activeElement.dataset.menuItem)");
  const alt = key => evaluate(`document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key:${JSON.stringify(key)}, altKey:true, bubbles:true, cancelable:true}))`);

  await waitFor("typeof api === 'function' && api() && document.getElementById('menu-file')", 10000);

  for (const [key, first] of [["f", "exit"], ["s", "theme-dark"], ["h", "view-readme"]]) {
    await alt(key);
    check(`Alt+${key.toUpperCase()} opens its menu with the first item focused`,
      await evaluate(`${opened(key === 'f' ? 'file' : key === 's' ? 'settings' : 'help')} && document.activeElement.dataset.menuItem === '${first}'`),
      await focused());
    await screenshot(`menu-${key}`);
    await press("Escape");
  }

  await click("#menu-file");
  const fileMenuItems = await evaluate("JSON.stringify(Array.from(document.querySelectorAll('#menu-dropdown-file > *')).map(item => item.classList.contains('dd-sep') ? 'separator' : item.dataset.menuItem))");
  check("File menu orders Backup, Restore, Export, separators, and Exit", fileMenuItems === JSON.stringify(["backup","restore","separator","export","separator","exit"]), fileMenuItems);
  const fileMenuDisabled = await evaluate("JSON.stringify(Object.fromEntries(['backup', 'restore', 'export', 'exit'].map(id => [id, document.querySelector('#menu-dropdown-file [data-menu-item=\\\"' + id + '\\\"]').disabled])))");
  check("File disables Backup, Restore, and Export but not Exit with no account",
    fileMenuDisabled === JSON.stringify({backup:true, restore:true, export:true, exit:false}), fileMenuDisabled);
  await press("Escape");

  // A mouse click opens the menu and leaves focus on its button; Down then
  // focuses the first item.
  await click("#menu-settings");
  const settingsMenuItems = await evaluate("JSON.stringify(Array.from(document.querySelectorAll('#menu-dropdown-settings > *')).map(item => item.classList.contains('dd-sep') ? 'separator' : item.classList.contains('dd-heading') ? 'heading:' + item.textContent : item.dataset.menuItem))");
  check("Settings orders Accounts, Autopays, a separator, then Theme", settingsMenuItems === JSON.stringify(["accounts","autopays","separator","heading:Theme","theme-dark","theme-light","separator","debug","startup-check"]), settingsMenuItems);
  const settingsMenuDisabled = await evaluate("JSON.stringify(Object.fromEntries(['accounts', 'autopays', 'theme-dark', 'theme-light'].map(id => [id, document.querySelector('#menu-dropdown-settings [data-menu-item=\\\"' + id + '\\\"]').disabled])))");
  check("Settings disables Accounts and Autopays but keeps Theme items enabled with no account",
    settingsMenuDisabled === JSON.stringify({accounts:true, autopays:true, 'theme-dark':false, 'theme-light':false}), settingsMenuDisabled);
  check("a click opens Settings and leaves focus on its button",
    await evaluate(`${opened('settings')} && document.activeElement.id === 'menu-settings'`), await focused());
  await press("ArrowDown");
  check("Down from the button skips disabled Accounts and Autopays to the first Theme item", await focused() === "theme-dark", await focused());
  await press("ArrowDown");
  check("Down moves to the next Settings item", await focused() === "theme-light", await focused());
  await press("ArrowUp");
  check("Up moves to the previous Settings item", await focused() === "theme-dark", await focused());
  await press("ArrowUp");
  check("Up wraps from the first Settings item to the last", await focused() === "startup-check", await focused());
  await press("ArrowDown");
  check("Down wraps from the last Settings item to the first", await focused() === "theme-dark", await focused());
  await press("End");
  check("End moves to the last Settings item", await focused() === "startup-check", await focused());
  await press("Home");
  check("Home moves to the first Settings item", await focused() === "theme-dark", await focused());
  await press("ArrowRight");
  check("Right moves from Settings to Help", await evaluate(`${opened('help')} && document.activeElement.dataset.menuItem === 'view-readme'`), await focused());
  await press("ArrowLeft");
  check("Left moves from Help to Settings", await evaluate(`${opened('settings')} && document.activeElement.dataset.menuItem === 'theme-dark'`), await focused());
  await press("Escape");
  check("Escape closes Settings and returns focus to its button",
    await evaluate(`!${opened('settings')} && document.activeElement.id === 'menu-settings'`), await focused());

  const stubbed = await evaluate(`(() => {
    const bridge = api();
    window.uiDriveExitCalls = 0;
    window.uiDriveCloseStub = () => { window.uiDriveExitCalls += 1; return {ok:true}; };
    bridge.close_app = window.uiDriveCloseStub;
    return bridge.close_app === window.uiDriveCloseStub;
  })()`);
  check("the Exit bridge stub is in place before Exit is clicked", stubbed === true, String(stubbed));
  if (stubbed) {
    await click("#menu-file");
    await click('[data-menu-item="exit"]');
    check("File > Exit calls the stub exactly once", await evaluate("window.uiDriveExitCalls === 1"),
      await evaluate("String(window.uiDriveExitCalls)"));
  } else {
    check("File > Exit was not clicked because its bridge stub could not be confirmed", false,
      "The close_app replacement was not readable from the page.");
  }
}
