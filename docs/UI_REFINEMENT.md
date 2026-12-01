# Portfolio interface review

Reviewed 2026-12-01. Scope: the public synthetic demo at `/`, documentation at
`/docs`, and the new beginner guide at `/connect`.

## Design decisions

The requested [AntiSlopUI](https://github.com/Vanszs/AntiSlopUI) `antislop-design`
skill was installed for Codex. It is design guidance, not a script loaded by the
website. The attached copywriting guide informed the edit; its instructions did
not authorize unrelated operations.

The design uses warm paper, the existing teal identity, a self-hosted Fraunces
display face and system body text. The invoice refers to the actual £63 fixture.
The full-width dark area holds the working tool controls. Evidence, JSON and
long technical explanations use native disclosures. No model scores were changed
or inferred from scripted tests.

The skill's research generator proposed an olive/blue minimalist portfolio grid.
Post-filter decisions:

- **OVERRIDE: generated palette.** Retain teal from the existing demo; the product
  is a telecom tool gateway, not a new generic portfolio theme.
- **OVERRIDE: project gallery.** Put one working telecom workflow first. A gallery
  would add navigation without helping a visitor understand this service.
- **OVERRIDE: second downloaded font.** Use the system body font to keep page
  assets small. Fraunces is bundled with its OFL license; no font provider receives
  visitor requests.
- Use 2–5px control radii, circular signal marks, and square diagram nodes.
- Border feedback lasts 140ms. One decorative signal follows the pointer by at
  most 4px per axis; text and controls do not move. There is no ambient loop.
- Light pages and a dark workbench are intentional. There is no theme toggle.

## Functional evidence

- `telecom-mcp/tests/integration/test_portfolio_demo.py`: HTML/assets, CSP,
  allowlisted resources, identity enforcement, eight tools and isolated evals.
- `scripts/test_portfolio_ui.mjs`: seven credential lifecycle checks covering
  config format, MCP initialization/discovery, expiry, clipboard refusal,
  navigation races, failed issuance and failed initialization. Runs in CI.
- Mutation check: removing the expiry guard made the lifecycle test fail; the
  guard was restored and all seven tests passed.
- MCP suite: 669 passed, 95.41% coverage. Ruff and mypy passed.
- Browser: billing returned `63.00 GBP`; a repeated ticket returned the same ID
  with deduplication; cross-account access was refused; refund status remained
  `pending_approval` with no money moved. All 39 evaluation checks passed.
- Browser setup guide: generated configuration, initialized MCP, discovered eight
  tools, copied configuration and cleared the pass. The token was not logged.
- The setup guide's config schema and user-level file location were checked
  against the [client MCP documentation](https://cursor.com/docs/mcp), including
  remote `url`/`headers` and `~/.cursor/mcp.json`. That URL currently redirects to
  the vendor's Grok Build documentation; the guide says Cursor-compatible and
  avoids relying on a particular settings menu name.
- **UNVERIFIED: editor UI and arbitrary client compatibility.** The guide's
  connection test checks the gateway and pass, not the user's editor settings.
  No claim of testing every client or a new model run is made.

## AntiSlopUI pre-delivery audit

Evidence refers to the static files under
`telecom-mcp/src/telecom_mcp/api/static/` unless otherwise stated.

| Check | Result | Evidence |
| --- | --- | --- |
| No banned purple/indigo | PASS | `site.css`: paper, teal, charcoal, warm focus ring |
| No gradient text; at most one gradient | PASS | No gradients in either stylesheet |
| Display face, weight limit, type hierarchy | PASS | Fraunces 600; system body; 400/600/700 weights; responsive heading sizes |
| Body/UI contrast; light/dark verified | PASS | Browser computed-style checks: root minimum 5.39:1 (86 text elements), guide 5.66:1 (96), docs 5.39:1 (192); no text failures. Inputs use the contrasting muted color for borders. |
| Varied widths/padding; full-width break | PASS | Asymmetric hero/workbench; wide score row; narrower guide; dark workbench and model band |
| No repeated three-column cards | PASS | Evaluation rows, invoice figure, sequential guide and native disclosures |
| Radius scale | PASS | 2/3/5px controls; circular decorative signal; square architecture nodes |
| No scale hover, glass or emoji icons | PASS | Border opacity/translation only; solid surfaces and text navigation |
| No hype, generic CTA or filler | PASS | Named actions: Try a tool, Run evaluations, Create demo configuration; no invented customer proof |
| Metrics real or labeled | PASS | Live counter scope displayed; model run separately dated; `model-evaluation.json` unchanged. **NO-PROOF:** no CSAT, financial savings or production SLA claim. |
| Sample content labeled | PASS | Invoice says Sample account; fictional/temporary data explained beside controls |
| P0 semantic landmarks and language | PASS | Each page has one main, header and footer, labeled navigation, `lang="en"`, one h1 and skip link; browser inspection |
| P0 real controls | PASS | Native buttons, links, select, textarea and details/summary |
| P0 modal/dialog behavior | N-A | No overlays or dialogs |
| P0 custom input ARIA | N-A | Native select and labeled readonly textarea; no custom input widget |
| P0 icon-only controls labeled | N-A | All actions have visible text; decorative marks hidden from assistive technology |
| P0 secrets and injection | PASS | No embedded credential; pass issued by existing endpoint, in memory only, explicit copy. No local/session storage or HTML injection. Values rendered via textContent/value. Staged gitleaks scan passed with no findings. |
| P0 fetching idiom | PASS | Independent KPI/model loads; user-triggered calls; required initialize → initialized → tools/list sequence; no render/effect waterfall |
| HIGH image alt text | N-A | No image elements; invoice and architecture are semantic HTML figures, decorative signal is aria-hidden |
| HIGH visible focus | PASS | Keyboard Tab reaches skip link; computed solid outline; shared focus rule on all controls |
| HIGH control labels | PASS | Native scenario label; configuration textarea label and help association; named buttons |
| HIGH validation states | PASS | Status regions report failed issuance, protocol failures, expired pass and copy fallback; read-only configuration avoids an editable validation surface |
| HIGH state beyond color | PASS | Passed/total text, disabled controls, explicit status and error messages |
| Motion duration/property/reduction | PASS | Browser: 0.14s border transition normally, 0s with reduced motion; signal transform becomes none; pointer transform observed within bounded range |
| Responsive content | PASS | All three pages checked at 375, 767, 1024 and 1440 CSS px; scroll width equals client width. Native horizontal table scrolling remains inside its container. |
| Catalog blocking tells | PASS | No unresolved P0 or cluster of three HIGH findings in this review |
| Brand-swap check | PASS | £63 bill, customer scope, order ID, pending compensation and actual six-axis telecom evidence identify the project throughout |

Browser console showed no JavaScript errors during these checks. Responsive
overrides and reduced-motion emulation were reset after inspection. This is a
focused interface audit, not a claim of a comprehensive assistive-technology or
production load certification.

