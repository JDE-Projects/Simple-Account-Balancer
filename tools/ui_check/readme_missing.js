// Checks that View README shows a plain error banner when README.txt is not
// present in the copied Simple Account Balancer app folder.

export default async function readmeMissing(helpers) {
  const { click, evaluate, waitFor, check, screenshot, fixture } = helpers;

  check("the fixture confirmed README.txt is absent", fixture && fixture.readme_absent === true, JSON.stringify(fixture));
  await waitFor("typeof api === 'function' && api()", 10000);
  await click("#menu-help");
  await click('[data-menu-item="view-readme"]');
  const shown = await waitFor("document.getElementById('errorNotice').style.display === 'inline-flex'", 5000)
    .then(() => true, () => false);
  const text = await evaluate("document.getElementById('errorNoticeText').textContent");
  check("View README shows a plain missing-file error", shown && text === "The README file isn't in the app folder.", text);
  await screenshot("readme-missing");
}
