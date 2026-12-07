// Checks the update window wording for up-to-date, update-available, and
// failed checks while the page bridge is stubbed and never contacts GitHub.

export default async function updateCheck(helpers) {
  const { click, evaluate, waitFor, check, screenshot } = helpers;
  const openCheck = async () => {
    await click("#menu-help");
    await click('[data-menu-item="check-updates"]');
    await waitFor("document.getElementById('updateModalScrim').classList.contains('open') && UPDATE.inFlight === null", 5000);
  };

  await waitFor("typeof api === 'function' && api()", 10000);
  await evaluate(`(() => {
    window.uiDriveUpdateResult = {update:false, current:'1.2.3'};
    window.uiDriveUpdateCalls = 0;
    api().check_update = () => { window.uiDriveUpdateCalls += 1; return Promise.resolve(window.uiDriveUpdateResult); };
    return api().check_update !== undefined;
  })()`);

  await openCheck();
  let message = await evaluate("document.getElementById('updateModalMsg').textContent");
  check("an up-to-date check uses the standard latest-version wording",
    message.includes("You're on the latest version (v1.2.3)."), message);
  await screenshot("update-up-to-date");
  await click("#updateModalClose");

  await evaluate("window.uiDriveUpdateResult = {update:true, version:'2.0.0', current:'1.2.3'}; true");
  await openCheck();
  message = await evaluate("document.getElementById('updateModalMsg').textContent");
  check("an available update uses the standard available-version wording",
    message.includes("Version v2.0.0 is available.") && message.includes("Get it on GitHub"), message);
  await screenshot("update-available");
  await click("#updateModalClose");

  await evaluate("window.uiDriveUpdateResult = {offline:true, reason:'Test failure'}; true");
  await openCheck();
  message = await evaluate("document.getElementById('updateModalMsg').textContent");
  check("a failed check uses the standard GitHub error wording and reason",
    message.includes("Couldn't reach GitHub to check for updates.") && message.includes("Test failure"), message);
  check("all update checks used the page stub", await evaluate("window.uiDriveUpdateCalls === 3"),
    await evaluate("String(window.uiDriveUpdateCalls)"));
  await screenshot("update-failed");
}
