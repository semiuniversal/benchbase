---
name: Publish
description: Publish the finished app as a static site to the attempt's shareable link (publish/ folder)
---

## When to use

When the app works and you are ready to share it. You can publish again any time; the link stays the same.

## How it works

Everything in this attempt's `publish/` folder is served as a website. The link is in `AGENTS.md` (step 4). `publish/index.html` is the page people open.

## Steps

1. Produce static files:
   - **Build tool (Vite, etc.):** set relative asset paths so the site works under a sub-path (Vite: `base: './'` in `vite.config.*`), then run the build (e.g. `npm run build` in `project/`).
   - **Plain HTML/JS/CSS:** the files themselves are the site.
2. Replace the contents of `publish/` with the built output, with `index.html` at the top level:
   ```sh
   rm -rf publish/* && cp -r project/dist/. publish/
   ```
   (Use the right output folder for your build; for plain files copy them from `project/`.)
3. Open the link in the browser and confirm the page loads and works. Fix and republish if not.

## Rules

- The published page may load scripts, styles, fonts and images over https, but may only send network requests (fetch, XHR, WebSocket, forms) to its own origin. Bundle data locally instead of calling external APIs.
- Do not put secrets, keys, or anything outside this attempt folder into `publish/`.
