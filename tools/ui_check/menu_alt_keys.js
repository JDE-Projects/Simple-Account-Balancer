// Checks that real Windows Alt+S and Alt+F input opens the matching menus
// with their first items focused in Simple Account Balancer.

export default async function menuAltKeys(helpers) {
  const { evaluate, waitFor, check, screenshot } = helpers;
  const opened = (key, firstItem) =>
    waitFor(`document.getElementById('menu-dropdown-${key}').classList.contains('open') && document.activeElement && document.activeElement.dataset.menuItem === '${firstItem}'`, 10000)
      .then(() => true, () => false);

  await waitFor("typeof api === 'function' && api() && STATE.startupCheck !== 'pending'", 15000);

  const off = await evaluate("api().save_startup_check(false)");
  check("the page signalled the Alt+S step", off && off.ok === true, JSON.stringify(off));
  const settingsOpened = await opened("settings", "theme-dark");
  check("a real Alt+S opens Settings with its first item focused", settingsOpened, "");
  if (settingsOpened) await screenshot("alt-s-settings");
  await evaluate("closeMenus(); true");

  const on = await evaluate("api().save_startup_check(true)");
  check("the page signalled the Alt+F step", on && on.ok === true, JSON.stringify(on));
  const fileOpened = await opened("file", "backup");
  check("a real Alt+F opens File with its first item focused", fileOpened, "");
  if (fileOpened) await screenshot("alt-f-file");
  await evaluate("closeMenus(); true");
}
