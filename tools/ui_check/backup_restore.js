// ui_drive backup and restore scenario. The fixture supplies automatic
// backups, a missing saved-copy record, and an old backup-folder setting that
// produces the one-time migration notice.

export default async function backupRestore(helpers) {
  const { click, evaluate, waitFor, check, screenshot, fixture } = helpers;
  const open = async () => {
    await click("#menu-file");
    await click('[data-menu-item="backup-restore"]');
    await waitFor("document.getElementById('backupRestoreModalScrim').classList.contains('open')", 5000);
  };

  await waitFor("typeof api === 'function' && api() && typeof api().get_backups_summary === 'function'", 10000);
  await waitFor("document.getElementById('registerWrap').style.display !== 'none'", 10000);
  const notice = await waitFor("document.getElementById('backupMigrationModalScrim').classList.contains('open')", 10000).then(() => true, () => false);
  check("the old backup-folder setting shows the migration notice", notice);
  if (notice) {
    const noticeText = await evaluate("document.getElementById('backupMigrationFacts').textContent + ' | ' + document.getElementById('backupMigrationNote').textContent");
    check("the migration notice names the old folder", noticeText.includes(fixture.old_backup_dir), noticeText);
    check("the migration notice says 1 backup was copied", noticeText.startsWith("Copied1 backupFrom") && noticeText.includes("You can restore it from File > Backup & Restore."), noticeText);
    await screenshot("backup-migration-notice");
    await click("#backupMigrationOk");
  }

  await open();
  check("File has one Backup & Restore item", await evaluate("document.querySelector('#menu-dropdown-file [data-menu-item=\"backup-restore\"]') !== null"));
  check("Backup facts show the last backup, kept count, saved copy path, and missing-file warning",
    await evaluate(`document.getElementById('bk-last-backup').textContent !== 'None yet' && document.getElementById('bk-kept').textContent.includes('going back to') && document.getElementById('bk-last-saved').textContent.includes(${JSON.stringify(fixture.missing_saved_path)}) && document.getElementById('bk-missing').offsetParent !== null`));
  await screenshot("backup-restore-backup");

  await evaluate(`(() => { const bridge = api(); window.uiDriveSaveBackupCopy = bridge.save_backup_copy; bridge.save_backup_copy = async () => ({ok:true, warning:'Saved-copy warning.'}); return true; })()`);
  await click("#bk-save-btn");
  await waitFor("document.getElementById('bk-status').textContent === 'Backup saved.'", 5000);
  check("Save a backup reports success and warnings", await evaluate("document.getElementById('bk-warning').textContent === 'Saved-copy warning.'"));
  await evaluate("api().save_backup_copy = window.uiDriveSaveBackupCopy; true");

  await click("#backupRestoreRestoreTab");
  await waitFor("document.querySelectorAll('#restoreList .rs-row').length > 0", 10000);
  check("Restore tab lists a pre-restore backup with its pill", await evaluate("document.querySelectorAll('#restoreList .rs-pill').length > 0"));
  check("the backup copied from the old folder is listed", await evaluate("RESTORE.backups.some(b => b.filename === 'balancer_20251215_090000.db')"));
  await screenshot("backup-restore-list");
  await click("#restoreList .rs-row:last-child");
  await waitFor("document.getElementById('rsScreenConfirm').style.display === 'block'", 10000);
  check("selecting a backup opens its preview", await evaluate("document.getElementById('restore-confirm-heading').textContent.startsWith('Backup from ')"));
  await click("button[onclick='cancelRestoreConfirm()']");
  await waitFor("document.getElementById('rsScreenList').style.display === 'block'", 5000);
  check("Back returns to the automatic backup list", true);
  await click("#restore-file-btn");
  await waitFor("document.getElementById('rsScreenConfirm').style.display === 'block'", 10000);
  const fileHeading = await evaluate("document.getElementById('restore-confirm-heading').textContent");
  check("a chosen saved file's preview names the file", fileHeading.startsWith("picked_backup.db, saved "), fileHeading);
  await screenshot("backup-restore-file-preview");
  await click("button[onclick='confirmRestore()']");
  const restored = await waitFor("!document.getElementById('backupRestoreModalScrim').classList.contains('open')", 15000).then(() => true, () => false);
  check("a chosen saved file restores and closes the window", restored);
}
