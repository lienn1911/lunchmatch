# LunchMatch

A campus lunch experiment: find nearby students ordering at the same time, choose a surprise meal within everyone's budget, then continue through a GrabFood Group Order link.

## The first test

One campus area, one lunch window, and a small voluntary group. A host opens a GrabFood Group Order and shares its link. Participants choose their own food and pay separately in Grab. A team member has tested the shared-link and separate-payment flow; the location matching and blind-choice experience still need a real group pilot.

## Product boundary

LunchMatch helps people form a group and decide where to eat. Grab handles the menu, checkout, payment, delivery, and order tracking. No one must share an exact home address with other participants. The first version uses a named campus pickup point and a short joining window.

See [MVP.md](MVP.md) for the current flow. The earlier direct-cart idea and restaurant research remain in [docs](docs/) as dated background, not current integration claims.

## Provenance

The original Loststar repository began with a blind-box lunch plan on 1 Dec 2026 (`cc4efb9`) and archived its restaurant research on 2 Dec 2026 (`8cd8f67`). This repository starts a clean implementation of the revised idea on 5 Dec 2026. Commit dates are not backdated.

## 华语计划

- [手机 App 使用流程](docs/APP-WORKFLOW-ZH.md)
- [SDLC 开发流程](docs/SDLC-ZH.md)

## Run locally

Run `python server.py`, then open http://127.0.0.1:8765/. See [local testing](docs/LOCAL-TEST-ZH.md).
