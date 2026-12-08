// Before running this scenario, start the native Open-dialog helper:
// $w = Start-Process pwsh -ArgumentList '-NoProfile','-File','"<app repo>\tools\ui_check\pick_file.ps1"' -WindowStyle Hidden -PassThru
// The helper enters the fixture's picked_backup.db into the Windows dialog.

export default async function backupRestore(helpers) {
  const { click, evaluate, waitFor, check, screenshot, fixture } = helpers;
  const openFileItem = async item => {
    await click("#menu-file");
    await click(`[data-menu-item="${item}"]`);
  };

  await waitFor("typeof api === 'function' && api() && typeof api().get_config === 'function'", 10000);
  await waitFor("document.getElementById('registerWrap').style.display !== 'none'", 10000);

  // 1. Both File actions are available with an account.
  await click("#menu-file");
  const fileActionsEnabled = await evaluate(
    "['backup', 'restore'].every(id => !document.querySelector('#menu-dropdown-file [data-menu-item=\\\"' + id + '\\\"]').disabled)"
  );
  check("File enables Backup and Restore with an account", fileActionsEnabled, String(fileActionsEnabled));
  await evaluate("closeMenus(); true");

  // 2. Reset the custom backup folder through the real bridge.
  await openFileItem("backup");
  await waitFor("document.getElementById('backupModalScrim').classList.contains('open')", 5000);
  const customFolderShown = await evaluate(`document.getElementById('bk-path').textContent === ${JSON.stringify(fixture.custom_backup_dir)} && document.getElementById('bk-reset-btn').offsetParent !== null`);
  check("Backup shows the custom folder and Reset to default", customFolderShown, await evaluate("document.getElementById('bk-path').textContent"));
  await click("#bk-reset-btn");
  await waitFor("document.getElementById('bk-reset-btn').offsetParent === null", 5000);
  const resetSaved = await evaluate("api().get_config().then(cfg => JSON.stringify({path:document.getElementById('bk-path').textContent, custom:cfg.backup_folder_is_custom, folder:cfg.backup_folder}))");
  const reset = JSON.parse(resetSaved);
  check("Reset saves the default backup folder", reset.custom === false && reset.path === reset.folder, resetSaved);

  // 3. Keep last through the real bridge: a valid count saves as typed, an
  // out-of-range one is clamped to 1..50. A save failure is forced with a
  // stand-in, since the settings file can't be made to fail from the page.
  const setKeep = value => evaluate(`document.getElementById('bk-keep').value = '${value}'; document.getElementById('bk-keep').dispatchEvent(new Event('change', {bubbles:true})); true`);
  // waitFor does not await a bridge promise, so each wait watches the page's
  // own copy, which changes only after Python has replied.
  await setKeep(3);
  await waitFor("STATE.backupKeep === 3", 5000).catch(() => {});
  const keepSaved = await evaluate("api().get_config().then(cfg => cfg.backup_keep)");
  check("Keep last saves a count of 3", keepSaved === 3, String(keepSaved));
  await setKeep(0);
  await waitFor("STATE.backupKeep === 1", 5000).catch(() => {});
  const clamped = await evaluate("api().get_config().then(cfg => JSON.stringify({saved:cfg.backup_keep, shown:document.getElementById('bk-keep').value, error:document.getElementById('bk-err').textContent}))");
  check("an out-of-range count of 0 is saved and shown as 1", clamped === JSON.stringify({saved:1, shown:"1", error:""}), clamped);
  await setKeep(3);
  await waitFor("STATE.backupKeep === 3", 5000).catch(() => {});
  await evaluate(`(() => {
    const bridge = api();
    window.uiDriveSetBackupKeep = bridge.set_backup_keep;
    bridge.set_backup_keep = async () => ({ok:false, error:"Couldn't save the backup count."});
    return true;
  })()`);
  await setKeep(7);
  await waitFor("document.getElementById('bk-err').textContent.length > 0", 5000).catch(() => {});
  const failedKeep = await evaluate("JSON.stringify({value:document.getElementById('bk-keep').value, error:document.getElementById('bk-err').textContent})");
  const failed = JSON.parse(failedKeep);
  check("a failed count save shows its error and the box returns to 3", failed.value === "3" && failed.error === "Couldn't save the backup count.", failedKeep);
  await evaluate("api().set_backup_keep = window.uiDriveSetBackupKeep; true");

  // 4. Stub the folder dialog's success and error replies.
  await evaluate(`(() => { const bridge = api(); window.uiDriveChooseBackupFolder = bridge.choose_backup_folder; bridge.choose_backup_folder = async () => ({ok:true, backup_folder:'C:/fixture-folder', backup_folder_is_custom:true}); return true; })()`);
  await click("button[onclick='chooseBackupFolder()']");
  await waitFor("document.getElementById('bk-path').textContent === 'C:/fixture-folder'", 5000).catch(() => {});
  const chosenFolder = await evaluate("document.getElementById('bk-path').textContent === 'C:/fixture-folder' && document.getElementById('bk-reset-btn').offsetParent !== null");
  check("Change folder updates the path and Reset button on success", chosenFolder, String(chosenFolder));
  await evaluate("api().choose_backup_folder = async () => ({ok:false, error:'Folder picker failed.'}); true");
  await click("button[onclick='chooseBackupFolder()']");
  await waitFor("document.getElementById('bk-err').textContent === 'Folder picker failed.'", 5000);
  check("Change folder shows its error", await evaluate("document.getElementById('bk-err').textContent === 'Folder picker failed.'"));
  await evaluate("api().choose_backup_folder = window.uiDriveChooseBackupFolder; true");

  // 5. Stub the save dialog's success and error replies.
  await evaluate(`(() => { const bridge = api(); window.uiDriveSaveBackupCopy = bridge.save_backup_copy; bridge.save_backup_copy = async () => ({ok:true}); return true; })()`);
  await click("#bk-save-btn");
  await waitFor("document.getElementById('bk-status').textContent === 'Backup saved.'", 5000);
  check("Save backup shows its success message", await evaluate("document.getElementById('bk-status').textContent === 'Backup saved.'"));
  await evaluate("api().save_backup_copy = async () => ({ok:false, error:'Save backup failed.'}); true");
  await click("#bk-save-btn");
  await waitFor("document.getElementById('bk-err').textContent === 'Save backup failed.'", 5000);
  check("Save backup shows its error", await evaluate("document.getElementById('bk-err').textContent === 'Save backup failed.'"));
  await evaluate("api().save_backup_copy = window.uiDriveSaveBackupCopy; true");

  // 6. Capture the Backup window in both themes, without saving a theme.
  await screenshot("backup-window-dark");
  await evaluate("applyTheme('light'); true");
  await screenshot("backup-window-light");
  await evaluate("applyTheme('dark'); true");
  await click("button[onclick='closeBackupModal()']");

  // 7. Preview the older backup, force restore to fail, then cancel to its list.
  await openFileItem("restore");
  await waitFor("document.querySelectorAll('#restoreList .restore-row').length > 0", 10000);
  const olderListed = await evaluate(`RESTORE.backups.some(backup => backup.filename === ${JSON.stringify(fixture.older_backup)})`);
  check("Restore lists the older backup", olderListed, String(olderListed));
  await click("#restoreList .restore-row:last-child");
  await waitFor("document.getElementById('rsScreenConfirm').style.display === 'block'", 10000);
  const restoreStubbed = await evaluate(`(() => { const bridge = api(); window.uiDriveRestoreBackup = bridge.restore_backup; bridge.restore_backup = async () => ({ok:false, error:'Restore failed.'}); return true; })()`);
  check("the failed restore stand-in is in place", restoreStubbed === true, String(restoreStubbed));
  await click("button[onclick='confirmRestore()']");
  await waitFor("document.getElementById('restore-confirm-err').textContent === 'Restore failed.'", 5000);
  const restoreFailureHeld = await evaluate("document.getElementById('rsScreenConfirm').style.display === 'block'");
  check("a failed restore shows its error and keeps confirmation open", restoreFailureHeld, String(restoreFailureHeld));
  await evaluate("api().restore_backup = window.uiDriveRestoreBackup; true");
  await click("button[onclick='cancelRestoreConfirm()']");
  await waitFor("document.getElementById('rsScreenList').style.display === 'block'", 5000);

  // 8. Capture the Restore list in both themes.
  await screenshot("restore-window-dark");
  await evaluate("applyTheme('light'); true");
  await screenshot("restore-window-light");
  await evaluate("applyTheme('dark'); true");

  // 9. Let pick_file.ps1 answer the real native Open dialog, then restore it.
  await click("#restore-file-btn");
  await waitFor("document.getElementById('rsScreenConfirm').style.display === 'block'", 30000);
  const pickedName = await evaluate("document.getElementById('restore-confirm-msg').textContent");
  check("the file restore confirmation names the picked backup", pickedName.includes(fixture.picked_backup), pickedName);
  await click("button[onclick='confirmRestore()']");
  await waitFor("!document.getElementById('restoreModalScrim').classList.contains('open')", 15000);
  const restoredPickedBackup = await evaluate("Promise.all([api().get_config(), api().get_transactions()]).then(([cfg, tx]) => JSON.stringify({account:cfg.account && cfg.account.name, transactions:tx.transaction_count, error:document.getElementById('restore-confirm-err').textContent}))");
  const restored = JSON.parse(restoredPickedBackup);
  check("file restore applies the picked backup and leaves no confirmation error", restored.account === "Picked Checking" && restored.transactions === 1 && restored.error === "", restoredPickedBackup);
}
