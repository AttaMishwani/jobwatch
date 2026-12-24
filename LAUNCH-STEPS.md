# Sarkari Naukri: steps before the public launch

Work through these in order. Each step says what is already done and what only you can do.

---

## 1. Turn on app alerts and test them on a real phone: DONE (24 Dec 2026)

The FCM_SERVICE_ACCOUNT secret is on GitHub, and the test alert arrived on a real phone (Infinix SMART 9)
and on the emulator. To test again later, use **Run workflow** with the test alert box ticked.
The steps below are kept for reference.

Already done: the app signs up for alerts by province and field, the job checker sends them, and the
"Run workflow" button has a **test alert** option that reaches only test builds of the app.

You do (about 5 minutes):

1. Make the key. Open Firebase:
   https://console.firebase.google.com/project/sarkari-naukri-2ab1f/settings/serviceaccounts/adminsdk
   Click **Generate new private key**, then **Generate key**. A `.json` file downloads.
   Keep it private: anyone with this file can send alerts to your users.
2. Add it to GitHub:
   https://github.com/AttaMishwani/jobwatch/settings/secrets/actions/new
   Name: `FCM_SERVICE_ACCOUNT`. Secret: open the .json file in Notepad, select everything, copy, paste. Click **Add secret**.
   Then delete the .json file from Downloads (and empty the Recycle Bin).
3. Install the test app on your phone: `Downloads\sarkari-naukri-test.apk`
   (or plug the phone in with USB debugging on and ask Claude to install it).
   Open it once, allow notifications, pick your choices and tap "Show my jobs".
4. Send a test alert:
   https://github.com/AttaMishwani/jobwatch/actions/workflows/watch.yml
   Click **Run workflow**, tick **Only send a test alert to test builds of the app**, click **Run workflow**.
   Within a minute the phone should show "Sarkari Naukri test alert". Tap it: the app should open.
5. Real alerts then go out on their own whenever new jobs are found.

---

## 2. Advert pictures from private sites: done

Pictures from jobz.pk and pakistanjobsbank.com are no longer shown or stored (319 removed).
Pictures hosted on government websites (.gov.pk, .gob.pk, .gop.pk) are still allowed.
Every job still has a "View original advert" button that opens the source page.

---

## 3. Move the PC check to an always-on server in Pakistan

Already done: `server/setup.sh` sets up everything on a fresh server with one command.

You do:

1. **Rent a small VPS** with these:
   - Location: **Pakistan** (the sites that block GitHub may also block foreign servers; a Pakistan IP is the safe choice).
     Ask the host to confirm the server is physically in Pakistan, not just a Pakistani company reselling a foreign server.
   - System: **Ubuntu 22.04 or 24.04**, 64-bit (x86-64)
   - Size: 1 CPU, **2 GB RAM** (Chrome needs it), 20 GB disk is plenty
   - You get an IP address and a root password or SSH key from the host.
2. **Log in** from Windows PowerShell: `ssh root@YOUR_SERVER_IP`
3. **Run the setup** (copy both lines):
   ```
   git clone https://github.com/AttaMishwani/jobwatch.git /tmp/jw
   sudo bash /tmp/jw/server/setup.sh
   ```
   It stops twice:
   - It prints a key and a link. Open the link, title it `jobwatch server`, paste the key, **tick "Allow write access"**, click Add key. Press Enter.
   - It asks for your ntfy topic. Paste the line from `C:\Users\ABDUR REHMAN\jw\topic.txt` and press Enter.
4. At the end it runs one check and shows the log. You should see lines like
   `ok   NADRA careers (official): ...` and `ok   Punjab Public Service Commission (official): ... listed`.
5. **Only after that works**, stop the Windows task so the two don't clash. In PowerShell on your PC:
   ```
   Disable-ScheduledTask -TaskName "Job Watch PC check"
   ```

Useful on the server: `sudo systemctl start jobwatch` (check now), `tail -n 30 /opt/jobwatch/pc.log` (see results).

---

## 4. Test with 10 to 20 real job seekers

Use `store/user-testing-kit.md`: who to invite, the 6 tasks to watch them do, the questions to ask (in Urdu and English)
and a sheet to note problems. Send them `Downloads\sarkari-naukri-test.apk` on WhatsApp, or wait for step 5 and send them the Play test link instead (easier and safer for them).

---

## 5. Closed test on Google Play

Already done: the release file `android\app\build\outputs\bundle\release\app-release.aab`, the store text
(`store/play-listing.md`), the icon, the feature graphic and 4 new screenshots (`store/screenshots/`).

You do:

1. Create a Google Play developer account: https://play.google.com/console/signup
   (one-time fee, and Google checks your identity; this can take a few days).
2. **Create app**: name "Sarkari Naukri: Govt Jobs PK", App, Free.
3. Fill in **Store listing** and **App content** from `store/play-listing.md`.
4. **Testing → Closed testing → Create track**. Add your testers' Gmail addresses (the same people as step 4).
   Upload `app-release.aab`. Keep **Play App Signing** on.
5. After the upload, open **Setup → App signing**, copy the **SHA-256 of the app signing key**, and send it to Claude.
   It has to be added to `assetlinks.json`, otherwise the Play version opens with a browser address bar.
6. Send the testers the opt-in link from the closed testing page.
7. New personal developer accounts must run a closed test with at least 12 testers for 14 days before Google
   allows a public release (check the exact current rule in Play Console). Use those 14 days for step 4.
8. Then apply for **Production** access in Play Console.
