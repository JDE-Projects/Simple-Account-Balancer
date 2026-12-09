// ui_drive export-presets scenario for Simple Account Balancer. Opens the
// Export window, picks each calendar range (This month, Last month, This year,
// Last year) with real clicks and keys, and checks the window holds the
// matching range token with no dates of its own (Python works out the dates).
// Then clicks Export with a stand-in for the save step that records what the
// window sends and reports a cancelled save, so no Save dialog opens. Last, it
// clicks Copy to clipboard with a stand-in that reports 2 rows copied, so the
// real clipboard is never touched.

export default async function exportPresets(helpers) {
  const { click, press, evaluate, waitFor, check, screenshot, fixture } = helpers;
  const modalOpen = id => `document.getElementById('${id}').classList.contains('open')`;
  const select = "#exportRangeSlot .range-select";

  await waitFor("typeof api === 'function' && api() && typeof api().get_config === 'function'", 10000);
  await waitFor("document.getElementById('registerWrap').style.display !== 'none'", 10000);

  await click("#menu-file");
  await click('[data-menu-item="export"]');
  await waitFor(modalOpen("exportModalScrim"), 5000);

  const options = JSON.parse(await evaluate(
    `JSON.stringify([...document.querySelectorAll('${select} option')].map(o => o.textContent))`
  ));
  const wantOptions = ["All history", "Last 7 Days", "Last 14 Days", "Last 30 Days", "Last 90 Days",
    "This month", "Last month", "This year", "Last year", "Custom"];
  check("Export range list shows the calendar choices before Custom",
    JSON.stringify(options) === JSON.stringify(wantOptions), JSON.stringify(options));

  // The list opens on All history; each step below moves from the previous pick.
  const picks = [
    { steps: 5, key: "this-month", token: "ThisMonth" },
    { steps: 1, key: "last-month", token: "LastMonth" },
    { steps: 1, key: "this-year", token: "ThisYear" },
    { steps: 1, key: "last-year", token: "LastYear" },
  ];
  for (const p of picks) {
    await click(select);
    for (let i = 0; i < p.steps; i++) await press("ArrowDown");
    await press("Enter");
    const picked = await waitFor(`document.querySelector('${select}').value === '${p.key}'`, 5000)
      .then(() => true).catch(() => false);
    const range = JSON.parse(await evaluate("JSON.stringify(exportRange)"));
    check(`${p.token} is picked and held with no dates`,
      picked && range.token === p.token && range.from === null && range.to === null,
      JSON.stringify(range));
  }

  // Back up to Last month and export it through the stand-in.
  await click(select);
  for (let i = 0; i < 2; i++) await press("ArrowUp");
  await press("Enter");
  await waitFor(`document.querySelector('${select}').value === 'last-month'`, 5000);
  const previewMatches = await waitFor(
    `document.getElementById('export-range-text').textContent === ${JSON.stringify(fixture.expected_range_text)} && ` +
    "document.getElementById('export-count-text').textContent === '2 transactions'", 5000
  ).then(() => true).catch(() => false);
  const preview = JSON.parse(await evaluate("JSON.stringify({range:document.getElementById('export-range-text').textContent,count:document.getElementById('export-count-text').textContent})"));
  check("Last month shows its effective range and transaction count", previewMatches, JSON.stringify(preview));
  await screenshot("export-last-month-dark");
  await evaluate("applyTheme('light'); true");
  await screenshot("export-last-month-light");
  await evaluate("applyTheme('dark'); true");

  const stubbed = await evaluate(`(() => { const bridge = api(); window.uiDriveExportCsv = bridge.export_csv; window.uiDriveExportArgs = null; bridge.export_csv = async (...args) => { window.uiDriveExportArgs = args; return {ok:true, cancelled:true}; }; return true; })()`);
  check("the export stand-in is in place", stubbed === true, String(stubbed));
  await click("#export-btn");
  await waitFor("window.uiDriveExportArgs !== null", 5000);
  const sent = JSON.parse(await evaluate("JSON.stringify(window.uiDriveExportArgs)"));
  check("Export sends the account, no dates, and LastMonth",
    JSON.stringify(sent) === JSON.stringify([fixture.account_id, null, null, "LastMonth"]),
    JSON.stringify(sent));
  await evaluate("api().export_csv = window.uiDriveExportCsv; true");
  const closed = await waitFor(`!${modalOpen("exportModalScrim")}`, 5000).then(() => true).catch(() => false);
  check("a cancelled save closes the Export window", closed, String(closed));

  // Reopen and click Copy to clipboard through a stand-in that reports 2 rows.
  await click("#menu-file");
  await click('[data-menu-item="export"]');
  await waitFor(modalOpen("exportModalScrim"), 5000);
  const copyStubbed = await evaluate(`(() => { const bridge = api(); window.uiDriveCopyExport = bridge.copy_export; window.uiDriveCopyArgs = null; bridge.copy_export = async (...args) => { window.uiDriveCopyArgs = args; return {ok:true, count:2}; }; return true; })()`);
  check("the copy stand-in is in place", copyStubbed === true, String(copyStubbed));
  await click("#export-copy-btn");
  await waitFor("window.uiDriveCopyArgs !== null", 5000);
  const copySent = JSON.parse(await evaluate("JSON.stringify(window.uiDriveCopyArgs)"));
  check("Copy to clipboard sends the account", copySent[0] === fixture.account_id, JSON.stringify(copySent));
  const copiedNote = await waitFor("document.getElementById('export-note').textContent === 'Copied 2 transactions.'", 5000)
    .then(() => true).catch(() => false);
  check("Copy to clipboard reports the rows copied", copiedNote,
    await evaluate("document.getElementById('export-note').textContent"));
  await evaluate("api().copy_export = window.uiDriveCopyExport; true");
  const copyClosed = await waitFor(`!${modalOpen("exportModalScrim")}`, 5000).then(() => true).catch(() => false);
  check("a finished copy closes the Export window", copyClosed, String(copyClosed));
}
