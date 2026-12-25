# JB-053 · RepOS front review

December 21, 2026 · Chromium · default theme, top of page, menu closed, signed out.

The job brief listed RepOS in batch 2 as “build next.” Sites also had an unpublished **RepOS | Private redesign** saved Dec 17 ET. I rendered its version 1 locally (70d787a). It had no deployment or preview URL. Both live domains returned CONNECT 403 from this environment. **Before** is the site's unmodified origin/main at 8969ba8 served at /, with external requests blocked. Live appearance and redirect remain unverified. Compare with production before considering any release.

| Dec 17 private draft | Current source | Proposed preview |
| --- | --- | --- |
| ![Dec 17 phone](screens/dec17-390.png) | ![Current phone](screens/before-390.png) | ![Preview phone](screens/after-390.png) |
| ![Dec 17 desktop](screens/dec17-1440.png) | ![Current desktop](screens/before-1440.png) | ![Preview desktop](screens/after-1440.png) |

Viewports are 390 × 844 and 1440 × 900. [Full phone preview](screens/full-390.png) · [Full desktop preview](screens/full-1440.png)

## Three decisions

1. **Name the audience immediately.** The current hero introduces Kevin and laboratory milestones. The draft names medical and real estate reps. Lead with RepOS and put Kevin's background below the product story, with links to the original biography, press and statement.
2. **Show a workday.** The draft's territory overview puts meetings beside pipeline status. Use the existing facts layout for a fictional day with Casey Ridge. Keep the four feature explanations within one tap. No dashboard or sign-in flow.
3. **Follow a dealer order.** The draft connects a store link, buyer checkout and role-specific results. Carry one fictional clinic through those steps in plain text so a rep can see where their work resumes. No active store or checkout.

## What stays from the public front

Measured before editing from index.html, including :root, #self-hosted-fonts and the page style block. Both style blocks and the menu script stay byte-identical for Netlify CSP. The Build Kit repos.json describes the dark portal dashboard. Its blue accent and Fraunces belong to that surface.

- Body uses Barlow with Noto Sans, Segoe UI and sans-serif fallbacks, 400 at 17/28.9px, #1c1915 on #f6f1e8. Libre Baskerville headings fall back to Noto Serif, Georgia and serif. H1 is 700 at 43.2/49.68px on phone and 81.6/93.84px on desktop.
- Hero uses #f6f1e8 and #d9d3c7 on #0d1b2a, 72px above and 56px below. The wrap has 20px side gutters and a 1080px cap. Keep the sticky 68px header with a 1px gold rule, Kevin's wordmark and the mobile Menu and Close control. Nav text is Barlow 600 at 15.2px on phone and 12.48px on desktop. Breakpoints are 380, 720 and 960px.
- Gold buttons use #0d1b2a on #e6c36a, Barlow 700 at 12.48/21.216px, 8.8px by 14.4px padding and a 44px minimum height. Ghost buttons use a 1px #d9d3c7 border. Action gap is 12px.
- Press cards use #fffdf9, 1px #e3d9c8 borders and 17.6px by 18.4px padding. Dark cards use #0d1b2a with #a07820 borders. Cards and buttons have square corners and no resting shadow.
- Original required contact inputs were empty, 52px high, #f6f1e8 on #12283a with a 1px #a07820 border. The preview omits the form, ad tag and production metadata. All primary actions stay on the page.

Serve the repository root with `python3 -m http.server 3011 --bind 127.0.0.1` and visit [the preview](http://127.0.0.1:3011/previews/jb053-repos-front/). The page uses the repository's existing /fonts/ files.
