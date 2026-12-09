# Simple Account Balancer

A checkbook register app: you log every debit and credit the moment it
happens, so the register is ahead of the bank and is the real answer to "how
much money do I actually have." For anyone who kept a check register or a
balance spreadsheet.

Built by [JDE-Projects](https://jde-projects.com), home of the Simple X Tools suite.

If you enjoyed this project and would like to buy me a coffee, check out my [Ko-fi](https://ko-fi.com/jdeprojects).

## Preview

<p align="center">
  <img src="screenshots/account-balancer-light-dark.png" width="900"
       alt="Simple Account Balancer in dark and light themes">
  <br><em>Dark and light themes</em>
</p>

## Highlights
- Available balance in the header reflects every transaction in the register,
  including pending future-dated entries, and recalculates automatically for
  out-of-order or backdated entries.
- Quick entry with payee autocomplete and freely editable categories.
- Same-day entries can be reordered: transactions sharing a date get a
  reorder button, so a forgotten entry can be slotted into place. Within-day
  order never changes the day's ending balance.
- Autopays: catalog a recurring bill or deposit once and the app posts it
  automatically each month. Bills that change month to month can be marked
  "variable" so each posting arrives as an estimate you confirm.
- Search, filtering, and shared date-range views (Last 7/14/30/90 days, or a
  custom range), plus an All | Withdraws | Deposits toggle for viewing one
  side of the register. Filters only change what's shown: balances always
  reflect the full register.
- Compare view for matching a selected range against an optional bank posted
  balance. Found marks are session-only, and the discrepancy finder helps
  track down any unexplained difference.
- Summary tab: where an account's money went, by category, for last month
  or the last 3 or 6 months, with money in, money out, and net across the
  top and a month-by-month chart for any category.
- Multiple accounts with a simple switcher.
- CSV export for any date range, including This month, Last month, This year,
  and Last year. Column names are on line 1, and the file name carries the
  account, range, and export date. **Copy to clipboard** in the same window
  copies those rows instead, ready to paste into Google Sheets or Excel.
- Automatic backups on launch and exit, kept in the backups folder next to
  the app.
- Save a backup copy anywhere you pick, such as a USB drive, and restore it
  later, including on a new computer straight from the first-launch screen.
- Local only - your data never leaves the machine.
- Checks GitHub Releases for a newer version (silent at startup; on demand it explains why a check failed).

## How it works
- Storage: a single SQLite database (`simple_account_balancer.db`) next to
  the exe, via the Python standard library. Money is stored as integer
  cents, never floats.
- Window: pywebview on the Qt backend (PySide6), UI in
  `simple_account_balancer-UI.html`.

## Download and run
Two ways to get it from the [Releases](../../releases) page - pick one:
- **Installer (recommended):** download `SimpleAccountBalancer-vX.Y.Z-setup.exe` and
  run it. Installs the app, adds a Start menu shortcut, and can be removed later
  from Add or Remove Programs. Installs just for you, no admin needed.
- **Portable .zip:** download `SimpleAccountBalancer-vX.Y.Z.zip`, extract it, and run
  `Simple Account Balancer.exe` from inside the extracted folder. No install - good for
  a locked-down PC or a USB stick. Keep the folder together.

Or install the same installer from the command line with WinGet:

```
winget install --exact --id JDE-Projects.SimpleAccountBalancer
```

Windows only, no Python or setup required. Unsigned, so SmartScreen may warn the
first time: More info > Run anyway.

## Updating

Simple Account Balancer doesn't update itself. **Help > Check for updates** tells you when a newer release is out, and the app also checks at startup unless **Settings > Check for updates at startup** is off; when it does, get the new version from the [Releases](../../releases) page the same way you first installed it.

- **Installer:** download the new `SimpleAccountBalancer-vX.Y.Z-setup.exe` and run it. It installs over your current copy and keeps your database, backups, and settings.
- **Portable .zip:** download and extract the new `SimpleAccountBalancer-vX.Y.Z.zip`. Copy `simple_account_balancer.db`, the `backups` folder, and `simple_account_balancer.pref` from the old folder into the new one to keep your data and settings.
- **WinGet:** run `winget upgrade --exact --id JDE-Projects.SimpleAccountBalancer`. It runs the installer over your current copy, same as above. The WinGet listing can trail a new release by a few days while Microsoft reviews it.

There are no stored secrets, so that's all you need to carry over.

## Verify this download (optional)
This release was built on GitHub from this public source, not on a personal
machine, and is signed with a build-provenance attestation. To confirm your
download is genuine, install the [GitHub CLI](https://cli.github.com) and run:

```
gh attestation verify SimpleAccountBalancer-vX.Y.Z.zip --repo JDE-Projects/Simple-Account-Balancer --signer-repo JDE-Projects/Build-Tools
```

A `Verification succeeded!` line means the file was built by the published
pipeline from this repo. You can also check the file against the published
`.sha256`.

## Build from source (optional)
- 64-bit Python 3.14 on PATH.
- `requirements.in` lists the direct packages (`pywebview`, `PySide6`, `qtpy`,
  `pyinstaller`, `truststore`). `requirements.txt` is the full locked list
  generated from it by uv 0.12.17, with a checksum for every package; it is
  never edited by hand.
- Keep `simple_account_balancer.py`, the `app/` folder,
  `simple_account_balancer-UI.html`, the `fonts/` folder, the `.ico`, and
  `.png` together.
- Run from source: `pip install --require-hashes -r requirements.txt`, then
  `python simple_account_balancer.py`
- Build the .exe: `Build_Simple_Account_Balancer.bat` -> `dist\Simple Account Balancer\Simple Account Balancer.exe`.
  The script builds inside a fresh `build\venv` each run and never changes the
  PC's own Python.

## Using it
1. On first launch, enter an account name and your starting balance as of a
   given date.
2. Log each debit or credit as it happens: date, payee, an optional category
   and notes, and the amount.
3. The header always shows your real, up-to-date balance.
4. For recurring bills and deposits, open **Autopays** in the register view
   and add each one once: what it pays, the day it should appear in the
   register, and the day it pays. The app enters them for you from then on.
   For a bill whose amount changes each month, tick "Variable amount": each
   posting shows an estimate marker until you confirm the real figure.
5. Use the Compare tab with your bank's posted balance. Mark entries Found as
   you match them. Marks are temporary and never change the register. If the
   unexplained difference is nonzero, the finder uses it automatically unless
   you enter a different amount.
6. Open the Summary tab to see where your money went. See
   [Summary tab](#summary-tab) below for how it counts.
7. Export any date range to CSV from File > Export…, or use Copy to clipboard
   there and paste the rows straight into a spreadsheet.

### Summary tab
- The Summary shows the account chosen at the top of the app. Switch
  accounts there to see another one.
- Pick **Last month**, **Last 3 months**, or **Last 6 months**. Periods are
  whole calendar months before the current one: in December, Last month is
  all of November and Last 3 months is September to November. The current
  month and anything dated after today are left out.
- **Money in** is every deposit in the period, **Money out** is every
  withdrawal, and **Net** is Money in minus Money out.
- The ring chart shows Money out by category. The 6 largest categories get
  their own slice. The 7th onward share one grey "Other" slice, and clicking
  Other in the list shows the categories inside it.
- Hover a slice or list row for its amount and share. Click one to see that
  category for each of the last 6 full months, with a dashed line at its
  average.
- The chart counts spending only. Deposits never change a category, so
  refunds and returns are not subtracted: $500 of clothes with $250 returned
  shows as $500 of Clothing, and the $250 counts in Money in.
- Transactions with no category show as "Uncategorized", in grey. A category
  deleted from the categories list without moving its transactions still
  counts, shown grey with "(removed)" after its name.
- "Transfer" is an ordinary category. Money moved to another account counts
  as spending in the account it leaves and as Money in for the account it
  reaches. The app does not link the two sides.
- Colors follow slice size, not the category, so a category's color can
  change from one period to the next. Every slice is named in the list.
- The Summary only reads your data. It never changes the register.

### Backups and restore
- The app backs up every account automatically when it opens and closes, in
  the backups folder next to the app. It keeps every backup from the last
  week, one a day going back about a month, and always at least the 10 newest.
  Copies taken just before a restore are kept separately, with the 3 newest
  retained. No backup is taken while there are no accounts yet.
- **File > Backup & Restore** has Backup and Restore tabs. **Save a backup...**
  on the Backup tab writes a copy of all your data anywhere you pick, such as
  a USB drive or cloud folder, and shows when and where the last copy was
  saved.
- The Restore tab lists automatic backups. **Choose a saved file...** opens
  any backup `.db` file. Before replacing anything, the app checks the file,
  shows how its accounts compare with yours, and saves a safety backup of your
  current data.
- A backup made by an older version is brought up to date as it is
  restored. A backup made by a newer version is refused: update the app
  first, then restore it.
- Backups hold your accounts and transactions only. App settings, such as the
  window size and position, stay with each computer.

### Moving to a new computer or reinstalling
1. On the old computer, open **File > Backup & Restore**, choose the Backup tab,
   and use **Save a backup...** to save a copy somewhere you can reach from
   the new one.
2. Install the app on the new computer and open it.
3. On the first-launch screen, choose **Restore from a backup...** and pick
   the saved file. A backup with no accounts in it is refused here, since
   there would be nothing to restore.

## Security and privacy
- Everything stays in the SQLite file next to the exe.
- No accounts, cloud, telemetry, or bank connections, ever.
- **Copy to clipboard** in the Export window puts your transactions on the
  Windows clipboard, where they stay until something else is copied over
  them. The app asks Windows to keep that copy out of clipboard history
  (Windows + V) and out of clipboard sync to your other devices. Any program
  running on your computer can still read the clipboard while the rows are
  on it, so copy something else when you are done if that matters to you.
- Optional debug log, off by default. When on, it writes
  `Debug_Log_MMDDYYYY_HHMMSS.txt` next to the app. Each file stops at 5 MiB
  and logging carries on in a new one. The app keeps the current file plus
  the three newest older ones (20 MiB at most) and deletes the rest. If the
  log can't be written, logging turns off and the app says so. It records
  actions and errors with record numbers, dates, and counts. It never records payees,
  categories, notes, amounts, balances, or account names, and any file path
  or quoted value inside an error message is replaced with `<path>` or
  `<text>`. It does show when you used the app and the dates of transactions
  you added or changed, so read it before attaching it to a bug report.
- **Network use.** Other than the job you ask of it, the app's only network call is a check to GitHub for a newer release, which sends only a version request. It runs at startup while **Settings > Check for updates at startup** is on (the default; turn it off and the app makes no network call on its own), and whenever you choose **Help > Check for updates**. It collects and sends no personal data, usage data, or analytics.
- **Privacy policy.** The full privacy policy for this app and the other JDE-Projects tools is at https://jde-projects.com/privacy.

## A note on how this was built
This project was built with AI assistance. The design decisions, feature
direction, and real-world testing were directed by me. The code was written
and revised with an AI assistant against that direction. Treat it like any
community tool: review and test it before relying on it.

## License
Released under the PolyForm Noncommercial License 1.0.0 (see [LICENSE](LICENSE)).
Personal and noncommercial use, modification, and noncommercial redistribution
are permitted; commercial use is not. Keep the copyright notice; no warranty.
This tool bundles third-party code; see
[THIRD-PARTY-LICENSES.txt](THIRD-PARTY-LICENSES.txt).

For commercial licensing, see the [JDE-Projects support page](https://jde-projects.com/support/#commercial-licensing).
