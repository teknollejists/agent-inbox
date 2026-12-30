# Screenshot and visual evidence

Screenshots are instructional evidence, not decoration and not a substitute for written steps.

## Storyboard before capture

Store the storyboard under `.docsmith/visuals/` using the shape in `assets/visual.example.json` and validate it with `docsmith.py visual`.

For each proposed image record:

- artifact and section;
- reader question;
- workflow step and required state;
- focal control or result;
- capture role, product/build, viewport, theme, locale, and seed data;
- whether annotation is needed;
- caption and alt-text intent;
- sensitivity risks; and
- revalidation trigger.

Reject images that do not help the reader locate, decide, interpret, or verify something.

## Capture

Use a controlled supported environment when possible. Before capture:

1. establish the declared starting state with healthy nodes, active services, and populated sample values;
2. use clean, readable lab names (e.g., `HQ-Gateway`, `Branch-A-Gateway`, `Finance-RDP`, `Accounting-Wiki`) and standard private/lab addresses (`10.x.x.x`, `192.168.x.x`, `192.0.2.x`) so the reader can follow the exact values between the prose, topology diagram, and screenshot;
3. remove only real credentials, tokens, private keys, or live customer PII—**never** mask `<input>` / `<textarea>` values with gray bars, and **never** replace lab IPs, hostnames, or friendly names with `[address omitted]`, `[host omitted]`, or `[identifier omitted]`;
4. set consistent viewport, zoom, theme, and locale, ensuring visual topology canvases and modal dialogs are captured in full without clipping below the fold;
5. execute the documented workflow so the screenshot shows a valid, enabled configuration rather than disabled error states; and
6. capture the decision point or observable result, not an arbitrary full page or a tiny disembodied strip of radio buttons.

Retain the unmodified original separately from annotated derivatives. Record provenance and a stable mapping from image to workflow and product version.

## Annotation

Crop around necessary context. Prefer one clear focal point. Use numbered callouts when order matters and a short legend when several elements must be compared. Do not cover the relevant value, state, error, or label. Never fabricate a UI state by compositing controls or results.

Use color and shape together so meaning survives grayscale and common color-vision differences. Preserve sufficient contrast. Avoid relying on tiny text that becomes unreadable at publication size.

## Captions and text equivalents

A caption states what the reader should conclude. Alt text describes the useful content and purpose, not every pixel. Essential instructions, values, and outcomes must also exist in text.

Bad caption: “Settings screen.”

Better pattern: “The applied status confirms the reviewed configuration is active; use the revision value to correlate the change with the audit record.”

## Verification

Inspect every visual at the actual output size and confirm:

- focal labels and values are legible;
- it matches the documented build and procedure;
- the preceding text prepares the reader to use it;
- the caption and alt text convey the intended conclusion;
- redaction did not remove teaching content;
- no sensitive data or irrelevant chrome remains;
- callouts match the written order; and
- a reader can still complete the task if the image does not load.

Hashes, dimensions, OCR, bounds checks, and image comparison are supporting checks only. A human must inspect instructional usefulness and privacy.

## Revalidation

Recheck an image after UI, theme, route, terminology, role, workflow, or output changes. If the image is stale but the text remains correct, remove it until it can be recaptured rather than publishing contradictory evidence.
