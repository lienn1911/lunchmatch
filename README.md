# MealMatch

Find a nearby meal group by restaurant or pickup point, join, and continue in Grab. Mystery meals can be offered separately by an organizer.

## The first test

The host selects a restaurant in Grab, imports the Group Order invitation, and selects a public pickup point. A participant finds and joins the group from a second phone. The host shares the Grab link when joining closes and can mark arrival manually.

Use the [real-user trial guide](docs/REAL-USER-TRIAL-ZH.md) to record what a participant actually completes. MealMatch does not place orders, verify payments, or track Grab delivery. The public release has the experimental lunch intent and separate test checkout switched off.

## Provenance

The original Loststar repository began with a blind-box lunch plan on 1 Dec 2026 (`cc4efb9`) and archived its restaurant research on 2 Dec 2026 (`8cd8f67`). This repository starts a clean implementation of the revised idea on 5 Dec 2026. Commit dates are not backdated.

## 华语计划

- [手机 App 使用流程](docs/APP-WORKFLOW-ZH.md)
- [SDLC 开发流程](docs/SDLC-ZH.md)

## Run locally

Run `python server.py`, then open http://127.0.0.1:8765/. See [local testing](docs/LOCAL-TEST-ZH.md).
