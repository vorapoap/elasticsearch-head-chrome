# Chrome Web Store listing for 0.5.0

Paste each block into the developer dashboard. Files are in this folder.

## Package tab

Upload: `dist/meh-0.5.0-chrome.zip` (build with `scripts/build.sh`)

## Store listing tab

### Description

```
Multi Elasticsearch Heads carries on the classic Elasticsearch Head and lets you look after several Elasticsearch clusters from one tab. Save your endpoints and switch between them from a dropdown instead of retyping URLs. Used by about 80,000 people a week.

New in 0.5
1. A cleaner look, with a dark mode
2. Text size buttons: make the text smaller to fit more indices on the screen, or larger to read easily
3. A JSON editor for queries: colours, line numbers, automatic indent, the line of a mistake marked as you type, and Ctrl+Enter to send
4. A clear login form when a cluster needs a user name and password, or cannot be reached
5. User name and password written into the cluster address now work (sent as a Basic Authorization header)

What it does
1. Save and switch between several Elasticsearch endpoints
2. Cluster overview: nodes, indices, shards and aliases at a glance
3. Indices tab with size, docs, deleted docs and shard counts
4. Any Request: send any query, with pretty JSON and plain JSON answers such as _cat/indices
5. Browser and Structured Query tabs to look through documents
6. Works with clusters that need a login: use the username and password fields, or write them into the cluster address

Your cluster addresses and credentials stay in your browser and go only to the clusters you connect to. The extension collects nothing.

Works in Chrome, Edge, Brave, Opera, Vivaldi and other Chromium browsers.
```

### Graphic assets

| Field | File |
|---|---|
| Store icon (128x128) | `store_icon_128.png` |
| Screenshot 1 | `store_1_overview.png` |
| Screenshot 2 | `store_2_json_editor.png` |
| Screenshot 3 | `store_3_dark.png` |
| Screenshot 4 | `store_4_indices.png` |
| Screenshot 5 | `store_5_structured_query.png` |
| Small promo tile (440x280) | `tile_440x280.png` |
| Marquee promo tile (1400x560) | `marquee_1400x560_light.png` |

Chrome allows five screenshots, so these replace the old ones.

### Additional fields

| Field | Value |
|---|---|
| Official URL | (leave as it is) |
| Homepage URL | `https://bizat.co/projects/multi-elasticsearch-heads/?utm_source=chrome-web-store&utm_medium=listing&utm_campaign=multi-elasticsearch-heads` |
| Support URL | `https://bizat.co/projects/multi-elasticsearch-heads/?utm_source=chrome-web-store&utm_medium=support&utm_campaign=multi-elasticsearch-heads#support` |

## Privacy tab

Nothing changes: the permissions are the same as 0.4.4 (host access to http and
https sites, because a cluster can be at any address). No remote code. No data
collected.
