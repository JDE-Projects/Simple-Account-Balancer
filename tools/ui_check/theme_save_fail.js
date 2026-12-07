// Checks that failed Settings saves show plain errors and keep the saved dark
// theme and enabled startup update check unchanged.

export default async function themeSaveFail(helpers) {
  const { click, evaluate, waitFor, check, screenshot } = helpers;

  await waitFor("typeof api === 'function' && api() && typeof api().save_theme === 'function'", 10000);
  await waitFor("STATE.startupCheck !== 'pending'", 10000);
  const startsDark = await evaluate("!document.body.classList.contains('light')");
  check("the app starts in the dark theme", startsDark, String(startsDark));

  await click("#menu-settings");
  await click('[data-menu-item="theme-light"]');
  const themeError = await waitFor("document.getElementById('errorNotice').style.display === 'inline-flex' && document.getElementById('errorNoticeText').textContent.includes('Could not save the theme setting')", 5000)
    .then(() => true, () => false);
  const themeText = await evaluate("document.getElementById('errorNoticeText').textContent");
  check("a failed theme save shows an error", themeError, themeText);
  check("the theme stays dark when the save fails", await evaluate("!document.body.classList.contains('light')"),
    await evaluate("document.body.className"));

  await click("#menu-settings");
  await click('[data-menu-item="startup-check"]');
  const startupError = await waitFor("document.getElementById('errorNotice').style.display === 'inline-flex' && document.getElementById('errorNoticeText').textContent.includes(\"Couldn't save the setting\")", 5000)
    .then(() => true, () => false);
  await click("#menu-settings");
  const checked = await evaluate("document.querySelector('[data-menu-item=\"startup-check\"]').getAttribute('aria-checked')");
  check("a failed startup-check save shows an error and stays checked", startupError && checked === "true", checked);
  await screenshot("theme-save-fail");
}
