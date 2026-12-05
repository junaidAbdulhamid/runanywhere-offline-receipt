# Offline Demo Receipt

A standalone, dependency-free CLI for reviewing the declared evidence behind a small, offline text demo. It is inspired by RunAnywhere’s on-device developer tooling. It does **not** connect to, install, or test RunAnywhere; the input is hand-authored fixture data. Its output is an assertion about the supplied record, not proof of offline behavior, privacy, or network isolation.

## Try it

Requires Python 3.9+ and no SDK, device, model weights, or API key.

```sh
python3 receipt.py demo.json
python3 -m unittest -v
```

The mixed demo intentionally exits **1**. Compare its exact JSON output to [expected.json](expected.json). The output is deterministic for the same input.

| Fixture | Result | Why |
| --- | --- | --- |
| `cached-local` | `EVIDENCED` | The selected model was recorded as already cached, loading and generation used that model locally, and local rendering produced a response marked usable. |
| `remote-rewrite` | `REQUIRES_CONNECTION` | The receipt explicitly declares a network-dependent rewrite after local generation. This does not claim the rewrite succeeded. |
| `missing-step` | `NEEDS_REVIEW` | The receipt shows a response but does not show how it was generated. |
| `empty-result` | `NEEDS_REVIEW` | All required stages are local, but the receipt marks the result empty. |

Exit codes: **0** = all submitted runs are evidenced; **1** = at least one run needs review or requires connectivity; **2** = malformed or unreadable input. A malformed input produces no report, only an error on stderr.

## Receipt contract

- Use a UTF-8 JSON document with `schema: "offline-demo-receipt/v1"` and a nonempty `runs` array. Every run has an `id`, `selected_model`, `session`, `cached_model_before_demo`, `steps`, and `response`. Model and run IDs are synthetic identifiers, not paths or file contents.
- The session is `offline`, `online`, or `unreported`. The cache field names the model already available before the demo, or is `null` when that evidence is unavailable. Neither a missing cache record nor an unverifiable session is classified as a confirmed remote dependency.
- List stages in observed order, including stages outside the model call, such as a rewrite. Each step has a unique stage, a location (`local`, `requires_connection`, or `unreported`), and a model ID or `null`. For a pass, the required `load`, `generate`, and `render` stages must appear in that order; both model stages must match the selected model. Any declared connectivity requirement wins over a positive signal elsewhere. Unreported location in any declared stage requires review.
- Response status is `usable`, `empty`, `error`, or `unreported`; the caller defines “usable” against the demo acceptance criterion. The checker neither reads nor records response text.
- Keep schema keys exact. The checker rejects malformed JSON, duplicate keys, duplicate run IDs/stages, unexpected fields, oversize input, and unknown enum values rather than silently treating them as local.

This only evaluates the receipt you supply. If you omit a real dependency entirely, it cannot discover it. It does not inspect a device, observe traffic, certify that a model is cached, verify response quality, or detect missing non-required stages. A demo can still rely on networked setup before the offline session. Keep that boundary in your presentation.

## Why the example fits

The [on-device SDK docs](https://docs.runanywhere.ai/sdks) distinguish model downloading/loading from generation; the [Swift starter](https://github.com/RunanywhereAI/runanywhere-ios) already shows on-device operation in airplane mode. This project demonstrates a complementary, explicit acceptance checklist for a mock workflow around a demo, not a claim of a missing feature or product defect.
