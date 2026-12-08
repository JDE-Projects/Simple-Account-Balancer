// ui_drive export-min-window scenario for Simple Account Balancer. Verifies
// the Export Custom date row fits at the app's persisted minimum window size.

export default async function exportMinWindow(helpers) {
  const { click, press, evaluate, waitFor, check, screenshot, fixture } = helpers;
  const modalOpen = id => `document.getElementById('${id}').classList.contains('open')`;

  await waitFor("typeof api === 'function' && api() && typeof api().get_config === 'function'", 10000);
  await waitFor("document.getElementById('registerWrap').style.display !== 'none'", 10000);
  // Restore runs after the window shows, then refits about 300 ms later.
  await new Promise(resolve => setTimeout(resolve, 3000));

  const metrics = JSON.parse(await evaluate(
    "JSON.stringify({outerWidth:window.outerWidth, innerWidth:window.innerWidth, dpr:window.devicePixelRatio})"
  ));
  const savedWidth = fixture.window.width / metrics.dpr;
  check("The page width stays at the saved minimum-window size", metrics.innerWidth <= 680 + 40,
    `inner ${metrics.innerWidth}px, outer ${metrics.outerWidth}px, saved ${Math.round(savedWidth)}px, dpr ${metrics.dpr}`);

  const chooseTheme = async key => {
    await click("#menu-settings");
    await click(`[data-menu-item="theme-${key}"]`);
    await waitFor(`document.body.classList.contains('light') === ${key === "light"}`, 5000);
  };
  const openExport = async () => {
    await click("#menu-file");
    await click('[data-menu-item="export"]');
    await waitFor(modalOpen("exportModalScrim"), 5000);
    await click("#exportRangeSlot .range-select");
    for (let index = 0; index < 5; index++) await press("ArrowDown");
    await press("Enter");
    await waitFor("document.querySelector('#exportRangeSlot .range-select').value === 'custom'", 5000);
  };
  const rangeFitsModal = async () => JSON.parse(await evaluate(`JSON.stringify((() => {
    const modal = document.querySelector('#exportModalScrim .modal').getBoundingClientRect();
    const elements = [...document.querySelectorAll('#exportRangeSlot .range-ctl, #exportRangeSlot .range-ctl *')]
      .filter(element => { const rect = element.getBoundingClientRect(); return rect.width > 0 && rect.height > 0; });
    return { modalRight: modal.right, elements: elements.map(element => ({
      tag: element.tagName, className: element.className, right: element.getBoundingClientRect().right
    })), fits: elements.every(element => element.getBoundingClientRect().right <= modal.right + 1) };
  })())`));
  const accountsFit = async () => JSON.parse(await evaluate(`JSON.stringify((() => {
    const modal = document.querySelector('#accountsModalScrim .accounts-modal').getBoundingClientRect();
    const elements = [...document.querySelectorAll('#accountsModalScrim .accounts-modal, #accountsModalScrim .accounts-modal *')]
      .filter(element => { const rect = element.getBoundingClientRect(); return rect.width > 0 && rect.height > 0; });
    return { modal:{left:modal.left, top:modal.top, right:modal.right, bottom:modal.bottom, width:modal.width, height:modal.height},
      fits:elements.every(element => { const rect = element.getBoundingClientRect(); return rect.left >= -1 && rect.top >= -1 && rect.right <= window.innerWidth + 1 && rect.bottom <= window.innerHeight + 1; }) };
  })())`));
  const openAccounts = async () => {
    await click('#menu-settings');
    await click('[data-menu-item="accounts"]');
    await waitFor(modalOpen('accountsModalScrim'), 5000);
    await click(`#accountsList [data-id="${fixture.account_id}"]`);
    await waitFor("document.getElementById('am-name').value !== ''", 5000);
  };

  await chooseTheme("dark");
  await openExport();
  const darkFit = await rangeFitsModal();
  check("Minimum window Export Custom range row stays inside the dark modal", darkFit.fits, JSON.stringify(darkFit));
  await screenshot("export-min-custom-dark");
  await click("#exportModalScrim .m-foot .btn");
  await waitFor(`!${modalOpen("exportModalScrim")}`, 5000);
  await openAccounts();
  const accountsDark = await accountsFit();
  check('Minimum window Accounts modal stays inside the dark page', accountsDark.fits, JSON.stringify(accountsDark.modal));
  await screenshot('accounts-min-dark');
  await click('#accountsCloseBtn');
  await waitFor(`!${modalOpen('accountsModalScrim')}`, 5000);

  await chooseTheme("light");
  await openExport();
  const lightFit = await rangeFitsModal();
  check("Minimum window Export Custom range row stays inside the light modal", lightFit.fits, JSON.stringify(lightFit));
  await screenshot("export-min-custom-light");
  await click("#exportModalScrim .m-foot .btn");
  await waitFor(`!${modalOpen("exportModalScrim")}`, 5000);
  await openAccounts();
  const accountsLight = await accountsFit();
  check('Minimum window Accounts modal stays inside the light page', accountsLight.fits, JSON.stringify(accountsLight.modal));
  await screenshot('accounts-min-light');
}
