<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/map-mobile-dark.svg">
  <source media="(max-width: 600px)" srcset="assets/map-mobile-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="assets/map-dark.svg">
  <img src="assets/map-light.svg" width="100%" alt="Barış Taşkıran. A contour map running from Lake Champlain to Mount Mansfield, with South Burlington, Vermont marked.">
</picture>
</p>

I'm Barış, a software engineer in South Burlington, Vermont. I've been at it for more than 15 years, mostly building for businesses with complicated days: crews to schedule, vans to track, a payroll that has to be right every week.

I build VEA Timeclock for a Vermont staffing agency, and I run a small studio called [802 Software](https://802.software).

[baristaskiran.dev](https://baristaskiran.dev) &nbsp;·&nbsp; [LinkedIn](https://www.linkedin.com/in/rbtaskiran) &nbsp;·&nbsp; [Email](mailto:rbtaskiran@gmail.com)

## Work

### [Dev+ Bar](https://github.com/therbta/devplusbar)

<sub>Public source · macOS · Swift</sub>

A menu-bar app for the things I kept opening browser tabs to check: reviews waiting on me, deploys, red workflows, the dev server still sitting on port 3000. When a build fails, it pulls the error line out of the log and puts it on the card.

There's no Dev+ Bar server. The app talks to GitHub, Vercel and Heroku with your own tokens, and those stay in the Keychain.

<p>
<picture>
  <source media="(max-width: 600px)" srcset="assets/devplusbar-mobile.webp">
  <img src="assets/devplusbar.webp" width="100%" alt="Two Dev+ Bar panels with sample data. One lists deploys, including a failed build with its error line. The other lists unpushed branches and the dev servers running on the Mac.">
</picture>
</p>

```sh
brew install --cask therbta/tap/devplusbar
```

[Website](https://devplusbar.pages.dev) &nbsp;·&nbsp; [Latest release](https://github.com/therbta/devplusbar/releases/latest)

### [VEA Timeclock](https://veatimeclock.com)

<sub>Commercial · Web, iPhone, Android</sub>

Time tracking, scheduling and employee records for staffing agencies. Workers punch in from their phone, see where their driver is, and find their paystubs in the same app. It comes in five languages, including Haitian Creole and Nepali, because the person being paid has to be able to read the timesheet.

[App Store](https://apps.apple.com/us/app/vea-employee/id6670502004) &nbsp;·&nbsp; [Google Play](https://play.google.com/store/apps/details?id=com.veatimeclock_mobile_app)

### [BTV Transit](https://apps.apple.com/us/app/btv-transit/id6824146774)

<sub>Free · iPhone · An 802 Software app</sub>

Bus trips across Vermont, planned on the phone from the published timetables, with no sign-up. Once you're on board it counts down the stops and chimes before yours, on the Lock Screen too. You can also give it a class schedule and it works backwards to the bus you need.

### [VT Scout](https://vtscout.com)

<sub>Independent · Web</sub>

A Vermont news site. An automated pipeline drafts most stories from public sources like State Police releases and USGS river gauges, and links each one. Most of the interesting work is in what it refuses to publish. It won't name someone who's been charged but not convicted, and a headline can't turn "cited" into "arrested." A story that fails a check doesn't go out.

### [Live Chat](https://802.software/live-chat)

<sub>Commercial · An 802 Software product</sub>

Website chat that answers from a site's own pages and can book an appointment in the same conversation. If the team has already written an answer to a question, the visitor gets that answer word for word, with no AI generation. If the site doesn't cover it, the chat says so and offers a person.

### Not out yet

[Wunity](https://wunity.net) is for meeting people on your flight, or stuck in the same airport. [StackPilot](https://802.software/portfolio/stackpilot) is Heroku monitoring for your phone, and it opens on whatever needs attention.

## How it gets built

I spend a lot of time on what happens when a record changes later. In payroll, a finalized run is saved as a snapshot, so correcting an old punch can't quietly change a check somebody already cashed.

I use Claude Code for refactors, tests and changes that touch a lot of files. The data model and the failure cases are where I slow down.

<table>
  <tr><td><b>Web</b></td><td>TypeScript, React, Next.js, Tailwind CSS</td></tr>
  <tr><td><b>Apps</b></td><td>React Native, Expo, Swift</td></tr>
  <tr><td><b>Server</b></td><td>Node.js, Express, PostgreSQL, Redis, Firebase, Supabase</td></tr>
  <tr><td><b>Hosting</b></td><td>AWS, Google Cloud, Heroku, Vercel, Docker</td></tr>
  <tr><td><b>Integrations</b></td><td>QuickBooks, Shopify, Google Calendar</td></tr>
</table>

## Away from the desk

I travel between Vermont and Türkiye, like a long drive, and usually have a drone with me. The footage ends up on [YouTube](https://www.youtube.com/@thebta-dev).

The map at the top is real terrain, drawn from USGS elevation data by [a script in this repo](assets/map.py). Below is the same ground from the side. My [website](https://baristaskiran.dev) shows the night sky over the same spot.

<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/profile-mobile-dark.svg">
  <source media="(max-width: 600px)" srcset="assets/profile-mobile-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset="assets/profile-dark.svg">
  <img src="assets/profile-light.svg" width="100%" alt="Elevation profile from Lake Champlain through South Burlington to the summit of Mount Mansfield, 18 miles away.">
</picture>
</p>
