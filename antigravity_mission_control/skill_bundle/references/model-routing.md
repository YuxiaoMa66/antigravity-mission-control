# Dynamic model routing

Always discover models at run time with:

```bash
agy-mc models
```

The wrapper uses strategy- and role-oriented preferences rather than assuming a permanent catalog. Use `select` to prepare three proposals; execution always pins the user's approved model.

## Three proposal strategies

| Strategy | Objective | Routing behavior |
| --- | --- | --- |
| A — Lightweight | Use role-appropriate reasoning for the smallest adequate team | Scout tries Helium Low, Medium, then High. Other roles try Medium, High, then Low. |
| B — Quality-first | Use faster workers for execution and deeper models for planning and review | Scout and implementer try Helium High, Medium, then Low. Planner and reviewer prefer Neon High, then Carbon High. |
| C — Quality-first Gemini High | Use one execution model for every role | Use Helium High or, when unavailable, the newest Hydrogen High, then the newest Flash High. |

Example proposal lookups:

```bash
agy-mc select --strategy A --role implementer
agy-mc select --strategy B --role reviewer --avoid-family claude
agy-mc select --strategy C --role planner
```

Where A and B propose an execution model, they try the listed effort order within Helium first, then within Hydrogen, then within Flash. B planners and reviewers try Neon High, Carbon High, Argon High, other Gemini High models outside the execution series, Claude Opus, and Claude Sonnet before trying Helium, Hydrogen and Flash. Where A or B falls back past the execution series to a Gemini High model, it uses the same Neon, Carbon, Argon order. Offer Carbon High in place of Neon for a planning or review role that needs the deepest long-horizon reasoning. Orchestrator slugs (`gemini-pro-orchestrator*`) pair a planner and an executor inside one AGY conversation with a fixed reasoning budget; they are never proposed automatically and are used only when the user pins one.

Claude and GPT share a quota group that is much smaller than the Gemini group. Propose the Gemini proposal for every role; do not offer Claude Opus as a per-role alternative. Note once in the roster that Claude is available if the user wants it for a specific role, and look it up with `agy-mc select --strategy B --role reviewer --avoid-family gemini` only when the user asks.

A and B may propose Helium, Hydrogen or Flash Medium and Low. These variants require explicit confirmation and `--non-high-gemini-confirmed` on the manifest. Pin a catalog-listed Gemini XHigh model explicitly under A or B using normal roster approval. C uses High for every role.

The selector reads the live catalog and orders versions numerically within each series and effort, so a slug such as `gemini-4.10-hydrogen-high` takes precedence over `gemini-4.9-hydrogen-high` regardless of catalog order. A new series name or slug format needs a routing review before joining the Helium/Hydrogen/Flash route. Helium slugs carry no version number (`gemini-helium-high`). Use the exact discovered slug when pinning another available model. Existing approvals and follow-ups keep their pinned model while that slug remains available.

For independent review, keep the reviewer on Gemini by default: use a separate conversation with an adversarial review prompt, and under B a different series from the implementer (Neon or Carbon reviewing Helium work). Disclose that the review was same-family. Pass `--avoid-family` matching the implementer's family (`gemini`, `claude`, or `gpt`) only when the user asks for a cross-family review or for the final acceptance review of a high-stakes change.

Before proposing a Claude or GPT model for any role, run `agy-mc usage`. If the Claude and GPT group's 5h window is at 0% or `unknown`, do not propose it; keep the role on Gemini and say why. If its weekly window is below 30%, propose it only with that number shown and the user's explicit confirmation.

`--avoid-family` does not apply to C because C requires Gemini for every AGY call. Gain independence there through separate conversations, adversarial prompts, and host verification. C is the quality-first B shape with the provider route fixed to Gemini Helium High with Hydrogen High and Flash High fallback.

Do not select a model by its display label. Use the exact slug returned by `agy models`. A pinned unknown slug fails instead of silently falling back; preserve that behavior.

## AGY parameter compatibility

The official [Headless mode documentation](https://antigravity.google/docs/cli/headless/) lists `--model` and `--effort` as separate optional overrides but does not define how `--effort` maps to Claude or GPT-OSS. Meanwhile, `agy models` exposes provider-specific variants directly in the available model slugs and labels.

For compatibility, this skill pins only the exact `--model` slug and never passes `--effort`:

- Gemini High and XHigh use exact slugs ending in `-high` and `-xhigh`, respectively.
- Claude uses the exact advertised Sonnet/Opus Thinking slug without extra reasoning parameters.
- GPT-OSS uses its exact advertised slug without extra reasoning parameters.

Do not infer provider parameters from another CLI or API. If a future AGY version documents a provider-specific control, update this rule only after checking the installed `agy --help` and official documentation.
