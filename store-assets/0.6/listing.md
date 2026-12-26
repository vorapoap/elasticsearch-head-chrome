# Store listing for 0.6.0 (Chrome Web Store and Edge Add-ons)

Paste each block into the dashboard. Files are in this folder.

## Package tab

Upload: `dist/meh-0.6.0-chrome.zip`, or `dist/meh-0.6.0-edge.zip` for Edge (build with `scripts/build.sh`)

## Store listing tab

### Description

```
Multi Elasticsearch Heads carries on the classic Elasticsearch Head and lets you look after several Elasticsearch clusters from one tab. Save your endpoints and switch between them from a dropdown instead of retyping URLs. Used by about 80,000 people a week.

New in 0.6
1. A Health tab: heap, CPU, load and disk for every node, with warnings when something needs attention
2. Why is my cluster yellow or red? See the reason each shard is unassigned, as Elasticsearch explains it
3. Live charts of indexing rate, search rate and average time, refreshed every 2, 5, 10 or 30 seconds
4. All your saved clusters in one list, with the status of each
5. The overview now loads even when your login may not use every request, and says what is missing
6. Sharper icons

What it does
1. Save and switch between several Elasticsearch endpoints
2. Cluster overview: nodes, indices, shards and aliases at a glance
3. Health tab: node load, disk space, warnings and live charts
4. Indices tab with size, docs, deleted docs and shard counts
5. Any Request: send any query from a JSON editor with colours and error marking, and read pretty JSON and plain JSON answers such as _cat/indices
6. Browser and Structured Query tabs to look through documents
7. Works with clusters that need a login: use the username and password fields, or write them into the cluster address
8. Dark mode, and buttons for smaller or larger text

Your cluster addresses and credentials stay in your browser and go only to the clusters you connect to. The extension collects nothing.

Works in Chrome, Edge, Brave, Opera, Vivaldi and other Chromium browsers.
```

### Graphic assets

| Field | File |
|---|---|
| Store icon (128x128) | `store_icon_128.png` |
| Screenshot 1 | `store_1_overview.png` |
| Screenshot 2 | `store_6_health.png` |
| Screenshot 3 | `store_2_json_editor.png` |
| Screenshot 4 | `store_3_dark.png` |
| Screenshot 5 | `store_4_indices.png` |
| Small promo tile (440x280) | `tile_440x280.png` |
| Marquee promo tile (1400x560) | `marquee_1400x560_light.png` |

Chrome allows five screenshots, so these replace the old ones. On Edge, add
`store_5_structured_query.png` as the sixth and use `edge_logo_300.png` as the logo.

### Additional fields

| Field | Value |
|---|---|
| Official URL | (leave as it is) |
| Homepage URL (Chrome) | `https://bizat.co/projects/multi-elasticsearch-heads/?utm_source=chrome-web-store&utm_medium=listing&utm_campaign=multi-elasticsearch-heads` |
| Support URL (Chrome) | `https://bizat.co/projects/multi-elasticsearch-heads/?utm_source=chrome-web-store&utm_medium=support&utm_campaign=multi-elasticsearch-heads#support` |

## Privacy tab

Nothing changes: the permissions are the same as 0.5.0 (host access to http and
https sites, because a cluster can be at any address). No remote code. No data
collected.
