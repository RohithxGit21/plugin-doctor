---
name: check
description: Report the token cost, hook time and duplicate skills of all enabled plugins.
disable-model-invocation: true
allowed-tools: Bash(python3 *)
---

Run this command once:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/plugin_doctor.py"
```

If it fails, show the error and stop. Otherwise report, in this order:

1. Total listed tokens per session, and the five most expensive plugins.
2. Tokens that `SessionStart` hooks add, and any hook that averages over 1,000 ms. Include its run count, because a few runs are weak evidence.
3. Names that more than one plugin ships.
4. At most three plugins worth reviewing, each with the number that puts it there.

Rules for reading the output:

- Token counts are estimates, and listed cost is an upper estimate. `?` means unknown, not zero.
- `a | b` and `one of:` mean the source is uncertain. Do not blame one plugin.
- A shared name is a hint, not a conflict: plugins have their own namespaces.
- The report does not show how often a plugin is used. Say so when you suggest reviewing one.

Do not disable, uninstall or edit anything unless the user asks.
