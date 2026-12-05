# Job alerts by email: LinkedIn, Indeed and more, for free

Spanish version: [job-alerts.es.md](job-alerts.es.md).

LinkedIn, Indeed, InfoJobs and Tecnoempleo need you to log in, and they block automated searches. But they all send new jobs by email for free. hireframe reads those emails, so you get those sites in your daily list without a paid plan, an agent or a browser.

## 1. Create the alerts (once, about 5 minutes)

| Site | How |
|---|---|
| LinkedIn | Search jobs with your title and region, set the filters (remote, last 24 hours), then turn on **Set alert**, daily, by email |
| Indeed | Search, then **Get new jobs for this search by email** |
| InfoJobs | Search, then **Crear alerta** |
| Tecnoempleo | **Alertas** in your account |

Make two or three alerts, one per title. Fewer, sharper alerts beat one wide one.

## 2. Export your mailbox into your folder

hireframe reads a mailbox export in `mail-inbox/` inside your private folder. Nothing is sent anywhere.

- **Apple Mail:** select your inbox, then **Mailbox, Export Mailbox**, and choose `mail-inbox` in your private folder. Wait until the name ends in `.mbox`, not `.partial.mbox`.
- **Thunderbird:** with the ImportExportTools NG add-on, right-click the inbox, **Export folder**, as mbox, into `mail-inbox`.
- **Gmail:** Google Takeout gives an mbox file, but it is slow. Easier: add your Gmail account to Apple Mail or Thunderbird and export from there.

Export once or twice a week. The same export also gives you rejections and replies (see [setup.md](setup.md)).

## 3. Turn on the source

`sources.csv` needs this line (new installs have it already):

```
yes,mail-alerts,Job alert emails,mail-inbox,LinkedIn, Indeed, InfoJobs and Tecnoempleo alerts
```

The next daily run reads alerts from the last 14 days, drops anything already in your history, and runs your rules on each listing.

## What it reads, honestly

- **LinkedIn:** title, company and place from the alert. Tested on real alerts. For up to 10 listings a day it also reads the public job page, so the remote, region and language rules run on the full description. LinkedIn limits these requests; when it refuses, the rest stay `unclear` until you open them.
- **Indeed, InfoJobs, Tecnoempleo:** the job links and titles in the email. Best effort, not yet tested on real alerts from these sites. Check the first results and tell us what is missing.
- An alert listing without a description is marked `unclear`, never `pass`. Open it before you decide.

Check it yourself: `python3 scripts/alerts.py --mbox ~/hireframe-private/mail-inbox`
