# Multi Elasticsearch Heads

Homepage, install and support: https://bizat.co/projects/multi-elasticsearch-heads/?utm_source=github&utm_medium=readme&utm_campaign=multi-elasticsearch-heads

A browser extension for Chrome, Edge and other Chromium browsers. It packs the excellent [Elasticsearch Head](https://github.com/mobz/elasticsearch-head) app, with these additions:

* A dropdown to keep several Elasticsearch clusters and switch between them
* A more minimal look
* Handles responses that are not JSON in the Any Request tab
* Logs in to clusters that need a user name and password (since 0.4.4)

## Install

* **Chrome:** [Chrome Web Store](https://chrome.google.com/webstore/detail/multi-elasticsearch-head/cpmmilfkofbeimbmgiclohpodggeheim), live since 2020.
* **Edge, Brave, Opera, Vivaldi:** install from the same Chrome Web Store page. In Edge, turn on "Allow extensions from other stores" when it asks.
* **Microsoft Edge Add-ons:** a listing is in review.

## Usage

1. Click the extension icon in the browser toolbar.
2. Type your Elasticsearch address at the top of the new tab, for example `http://localhost:9200`.
3. Click Connect.

## Clusters that need a login

Elasticsearch 8 and later turns security on by default. There are two ways to log in.

1. **Put the user name and password in the address:**
   `http://elastic:changeme@myhost:9200`
   From 0.4.4 the extension takes them out of the address and sends them as a Basic Authorization header. Chrome blocks passwords written in addresses, so this did not work in 0.4.3 and earlier. The status line hides the password.
2. **Add them to the extension link** as `auth_user` and `auth_password`:
   `chrome-extension://cpmmilfkofbeimbmgiclohpodggeheim/elasticsearch-head/index.html?base_uri=http://myhost:9200&auth_user=elastic&auth_password=changeme`

If your password has `@`, `:` or `/` in it, percent-encode those characters in the address (`%40`, `%3A`, `%2F`).

## Usage tips

You can bookmark a cluster so you don't have to type its address each time. Add `base_uri` to the extension link:

* Local server:
  `chrome-extension://cpmmilfkofbeimbmgiclohpodggeheim/elasticsearch-head/index.html?base_uri=http://localhost:9200`
* Remote server reached through an SSH jump host:
  * Open the tunnel (port 29200 in this example):
    `ssh -N -L 29200:myeshost:9200 myusername@jumphost`
  * Then use `chrome-extension://cpmmilfkofbeimbmgiclohpodggeheim/elasticsearch-head/index.html?base_uri=http://localhost:29200`

The ID in these links is the Chrome Web Store copy. If you installed from Edge Add-ons, copy the ID from `edge://extensions`.

## Why this exists

Elasticsearch 5 removed the ability to run Elasticsearch Head as a plugin. A browser extension needs no web server of your own, and it avoids CORS without changing your Elasticsearch settings. The original Head makes it hard to switch between clusters, and bookmarks alone were not enough, so this version adds the cluster dropdown.

## Changes

* **0.6.1**: the tables on the Browser and Structured Query tabs show the fields of each document again on Elasticsearch 8 and OpenSearch 2, which no longer send a document type. The empty `_type` column is gone there.
* **0.6.0**: new icons (Lucide). New Health tab. Heap, CPU, load and disk for each node; warnings for full disks, high heap, rejected work, tripped circuit breakers and the shard limit; the reason each shard is unassigned, from Elasticsearch itself; live charts of indexing rate, search rate and average time; and one row per saved cluster. It asks the cluster every 2, 5, 10 or 30 seconds, and only while the tab is on show. The overview now loads even when the login has no permission for some requests, and says which ones failed. "Refresh quickly" now means every 2 seconds and never sends a new round before the last one has answered. A login given in an `auth_user` link is no longer sent to the next cluster you open.
* **0.5.0**: new look. A cleaner header with the cluster list, health and an "Add cluster" button, tabs with icons, larger text in the system font, a dark mode (the moon button), and two A buttons that change the text size from 70% to 150%, so a smaller size fits more indices on the screen. Removing a cluster now asks first. New icon. The Any Request tab has a JSON editor: colours, line numbers, automatic indent and closing brackets, the line of a mistake marked as you type, a Format button, and Ctrl+Enter (Cmd+Enter on a Mac) to send.
* **0.4.5**: a cluster that needs a login, refuses one, or cannot be reached now shows a connect form with the reason, instead of a blank page or the browser's own sign-in box. First run shows "Add your first cluster".
* **0.4.4** (December 2026): user name and password in the cluster address now work. They are sent as a Basic Authorization header. Fixed a typo in the store description.
* **0.4.3**: the previous release.
