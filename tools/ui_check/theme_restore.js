// Checks that a theme saved by an earlier session is applied at launch in
// Simple Account Balancer. The fixture saves Light before the app starts.

export default async function themeRestore(helpers) {
  const { evaluate, waitFor, check, screenshot } = helpers;
  await waitFor("typeof api === 'function' && api() && STATE.startupCheck !== 'pending'", 15000);

  const state = await evaluate("({theme: STATE.theme, light: document.body.classList.contains('light'), themeClass: document.body.classList.contains('theme-light')})");
  check("the saved Light theme is applied at launch", state.theme === "light" && state.light && state.themeClass, JSON.stringify(state));

  await evaluate("openMenu(menuDefinitions.findIndex(d => d.key === 'settings')); true");
  const checked = await evaluate("(() => { const item = document.querySelector('[data-menu-item=\"theme-light\"]'); return !!item && item.getAttribute('aria-checked') === 'true'; })()");
  check("Settings shows Light as the chosen theme", checked, "");
  await screenshot("light-at-launch");
  await evaluate("closeMenus(); true");
}
