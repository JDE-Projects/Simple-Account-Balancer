// ui_drive Accounts scenario: the one-view manager, switcher, Autopays, and Export.
export default async function accounts(helpers) {
  const { click, type, press, keysFocused, evaluate, waitFor, check, screenshot, fixture } = helpers;
  const open = id => `document.getElementById('${id}').classList.contains('open')`;
  const listState = async () => JSON.parse(await evaluate("JSON.stringify([...document.querySelectorAll('#accountsList [data-id]')].map(row => ({id:Number(row.dataset.id),name:row.querySelector('.acct-row-name').textContent.trim(),marked:!!row.querySelector('.acct-menu-check'),selected:row.classList.contains('sel')})))"));
  const header = async () => JSON.parse(await evaluate("JSON.stringify({name:acctName.textContent,balance:balanceBig.textContent})"));
  const openAccounts = async () => { await click('#menu-settings'); await click('[data-menu-item="accounts"]'); await waitFor(open('accountsModalScrim'), 5000); };
  const theme = async key => { await click('#menu-settings'); await click(`[data-menu-item="theme-${key}"]`); await waitFor(`document.body.classList.contains('light') === ${key === 'light'}`, 5000); };
  const exportOpen = async () => { await click('#menu-file'); await click('[data-menu-item="export"]'); await waitFor(open('exportModalScrim'), 5000); await click('#exportRangeSlot .range-select'); for(let i=0;i<5;i++) await press('ArrowDown'); await press('Enter'); };
  const exportFits = async () => JSON.parse(await evaluate(`JSON.stringify((()=>{const m=document.querySelector('#exportModalScrim .modal').getBoundingClientRect(),e=[...document.querySelectorAll('#exportRangeSlot .range-ctl,#exportRangeSlot .range-ctl *')].filter(x=>x.getBoundingClientRect().width&&x.getBoundingClientRect().height);return {fits:e.every(x=>x.getBoundingClientRect().right<=m.right+1)}})())`));

  await waitFor("typeof api === 'function' && api() && typeof api().get_config === 'function'", 10000);
  await waitFor("registerWrap.style.display !== 'none'", 10000);
  await openAccounts();
  const initial = await listState();
  check('Accounts opens with all names, no check marks, and no selected account', ['Savings','Credit Union','Checking'].every(n=>initial.some(r=>r.name===n)) && !initial.some(r=>r.marked) && !initial.some(r=>r.selected) && await evaluate("document.getElementById('am-name').disabled && document.getElementById('am-balance').disabled && document.getElementById('am-date').disabled && document.getElementById('accountsSaveBtn').disabled && document.getElementById('accountsDeleteBtn').disabled && document.getElementById('accountsTxCount').textContent === 'Pick an account on the left to edit it.'"), JSON.stringify(initial));
  await screenshot('accounts-none');

  await click(`#accountsList [data-id="${fixture.savings_id}"]`); await waitFor("document.getElementById('am-name').value === 'Savings'",5000);
  check('Picking Savings loads its values, heading, transaction count, and selected row', await evaluate(`document.getElementById('am-balance').value==='2500.00'&&document.getElementById('am-date').value==='2026-01-01'&&document.getElementById('accountsHeading').textContent==='Savings'&&document.getElementById('accountsTxCount').textContent==='2 transactions'&&document.querySelector('#accountsList [data-id="${fixture.savings_id}"]').classList.contains('sel')`), '');
  await screenshot('accounts-savings');
  const beforeSavings=await header(); await type('#am-balance','2600.00'); await click('#accountsSaveBtn'); await waitFor(open('accountsConfirmPop'),5000);
  const confirm=await evaluate("document.getElementById('am-confirm-msg').textContent");
  check('Saving a changed Savings balance opens the confirmation over the still-open Accounts window', confirm.includes('2 transactions')&&confirm.includes('$2,500.00')&&await evaluate(open('accountsModalScrim')),confirm);
  await screenshot('accounts-confirm'); await click('#accountsConfirmPop .btn:not(.primary)'); await waitFor(`!${open('accountsConfirmPop')}`,5000);
  check('Cancelling the balance confirmation keeps the edited balance',await evaluate("document.getElementById('am-balance').value==='2600.00'"),'');
  await click('#accountsSaveBtn'); await waitFor(open('accountsConfirmPop'),5000); await click('#accountsConfirmPop .btn.primary'); await waitFor("document.getElementById('am-name').value==='Savings'",10000);
  const saved=await evaluate(`api().get_account(${fixture.savings_id})`);
  check('Confirming the Savings balance change keeps it selected and stores 260000 cents without changing the header',saved.ok&&saved.account.starting_balance_cents===260000&&(await header()).name===beforeSavings.name&&(await header()).balance===beforeSavings.balance,JSON.stringify(saved));

  await type('#am-name','Savings revised'); await click(`#accountsList [data-id="${fixture.checking_id}"]`); await waitFor(open('accountsDiscardPop'),5000); await click('#accountsDiscardKeepBtn');
  check('Keeping unsaved Savings edits leaves Savings and its typed name in place',await evaluate("document.getElementById('am-name').value==='Savings revised'&&document.getElementById('accountsHeading').textContent==='Savings'"),'');
  await click(`#accountsList [data-id="${fixture.checking_id}"]`); await waitFor(open('accountsDiscardPop'),5000); await click('#accountsDiscardBtn'); await waitFor("document.getElementById('am-name').value==='Checking'",5000);
  const unchanged=await evaluate(`api().get_account(${fixture.savings_id})`); check('Discarding the Savings edit loads Checking and leaves stored Savings unchanged',unchanged.account.name==='Savings',JSON.stringify(unchanged));

  await type('#am-name','Checking Main'); await click('#accountsSaveBtn'); await waitFor("document.getElementById('accountsHeading').textContent==='Checking Main'",10000);
  check('Renaming Checking updates the header and Accounts list without a confirmation',(await header()).name==='Checking Main'&&await evaluate("[...document.querySelectorAll('#accountsList .acct-menu-item span:last-child')].some(x=>x.textContent.trim()==='Checking Main')&&!document.getElementById('accountsConfirmPop').classList.contains('open')"),JSON.stringify(await header()));

  await click('#accountsAddBtn'); await waitFor("document.getElementById('accountsHeading').textContent==='New account'",5000); const n=new Date(),today=`${n.getFullYear()}-${String(n.getMonth()+1).padStart(2,'0')}-${String(n.getDate()).padStart(2,'0')}`;
  check('Add account selects a New account row and opens the default Create form',await evaluate(`document.querySelector('#accountsList [data-id="new"]').classList.contains('sel')&&document.getElementById('am-name').value==='Checking'&&document.getElementById('am-date').value==='${today}'&&document.getElementById('accountsCreateBtn').style.display!=='none'&&document.getElementById('accountsSaveBtn').style.display==='none'&&document.getElementById('accountsDeleteBtn').style.display==='none'`),'');
  await screenshot('accounts-new'); await type('#am-name','Brokerage'); await type('#am-balance','10.00'); await click('#accountsCreateBtn'); await waitFor("document.getElementById('accountsHeading').textContent==='Brokerage'",10000);
  const brokerage=await listState(); check('Creating Brokerage selects it in the list and shows it in the header',brokerage.some(r=>r.name==='Brokerage'&&r.selected)&&(await header()).name==='Brokerage',JSON.stringify(brokerage));

  // The list's order is the app's, so start on the row just above Credit Union.
  const rowsNow=await listState(); const creditAt=rowsNow.findIndex(r=>r.name==='Credit Union'); const above=rowsNow[creditAt-1];
  await click(`#accountsList [data-id="${above.id}"]`); await waitFor(`document.getElementById('am-name').value===${JSON.stringify(above.name)}`,5000);
  // Space, not Enter: the driver's press('Enter') sends no key text, so the
  // browser never treats it as a button press. Both keys pick a row for a person.
  await press('ArrowDown'); await keysFocused(' '); await waitFor("document.getElementById('am-name').value==='Credit Union'",5000);
  check('Accounts list keyboard Down then Space loads the next account, Credit Union',await evaluate("document.getElementById('accountsHeading').textContent==='Credit Union'"),'');
  await click('#accountsDeleteBtn'); await waitFor(open('accountsDeletePop'),5000); await type('#am-delete-input','Wrong name'); check('Delete stays disabled for a wrong account name',await evaluate("document.getElementById('am-delete-confirm-btn').disabled"),''); await type('#am-delete-input','Credit Union'); check('Delete enables for the exact account name',await evaluate("!document.getElementById('am-delete-confirm-btn').disabled"),''); await click('#am-delete-confirm-btn'); await waitFor(`!${open('accountsDeletePop')}`,10000);
  const afterCredit=await listState(); check('Deleting Credit Union removes it and returns Accounts to nothing selected while Brokerage remains in the header',!afterCredit.some(r=>r.name==='Credit Union'||r.selected)&&(await header()).name==='Brokerage',JSON.stringify(afterCredit));

  const brokerageRow=(await listState()).find(r=>r.name==='Brokerage'); await click(`#accountsList [data-id="${brokerageRow.id}"]`); await waitFor("document.getElementById('accountsHeading').textContent==='Brokerage'&&!document.getElementById('accountsDeleteBtn').disabled",5000); await click('#accountsDeleteBtn'); await waitFor(open('accountsDeletePop'),5000); await type('#am-delete-input','Brokerage'); await click('#am-delete-confirm-btn'); await waitFor(`!${open('accountsDeletePop')}`,10000);
  const afterBrokerage=await listState(),afterHeader=await header(); check('Deleting showing Brokerage leaves another remaining account showing in the header',['Savings','Checking Main'].includes(afterHeader.name)&&afterBrokerage.some(r=>r.name===afterHeader.name)&&!afterBrokerage.some(r=>r.name==='Brokerage'),JSON.stringify(afterBrokerage));

  await click('#accountsCloseBtn'); await waitFor(`!${open('accountsModalScrim')}`,5000); await click('#acctTrigger'); await waitFor("document.getElementById('acctMenu').classList.contains('open')",5000); const items=JSON.parse(await evaluate("JSON.stringify([...document.querySelectorAll('#acctMenu > *')].map(x=>x.classList.contains('acct-menu-sep')?'separator':(x.querySelector('.acct-menu-check + span')||x).textContent.trim()))"));
  check('Account dropdown lists remaining accounts, then a separator and Manage accounts, with no Add account',items.length===4&&items[2]==='separator'&&items[3]==='Manage accounts'&&items.includes('Savings')&&items.includes('Checking Main'),JSON.stringify(items)); await click('#acctMenu .acct-menu-item:last-child'); await waitFor(open('accountsModalScrim'),5000); check('Manage accounts closes the dropdown and opens Accounts with nothing selected',await evaluate("!document.querySelector('#accountsList .acct-menu-item.sel')"),''); await click('#accountsCloseBtn');

  await click('#menu-settings'); await click('[data-menu-item="autopays"]'); await waitFor(open('autopayModalScrim'),10000); check('Settings > Autopays opens the Autopays modal',true,''); await click('#autopayModalScrim .m-foot .btn'); await click('#tabActions .btn'); await waitFor(open('autopayModalScrim'),10000); check('The toolbar Autopays button opens the Autopays modal',true,''); await click('#autopayModalScrim .m-foot .btn');
  await theme('dark'); await exportOpen(); const dark=await exportFits(); check('Export Custom range row stays inside the modal in dark theme',dark.fits,JSON.stringify(dark)); await screenshot('export-custom-dark'); await click('#exportModalScrim .m-foot .btn'); await theme('light'); await exportOpen(); const light=await exportFits(); check('Export Custom range row stays inside the modal in light theme',light.fits,JSON.stringify(light)); await screenshot('export-custom-light'); await click('#exportModalScrim .m-foot .btn');
  await openAccounts(); await click(`#accountsList [data-id="${fixture.savings_id}"]`); await waitFor("document.getElementById('am-name').value==='Savings'",5000); await screenshot('accounts-light');
}
