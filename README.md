# plugin-doctor

See what your Claude Code plugins cost you, all at once.

`claude plugin details` estimates the cost of one plugin and does not count
text that hooks add to the conversation. This tool covers every enabled plugin
and measures the hooks from your own session history.

## Use it as a Claude Code plugin

Install it from inside Claude Code:

```
/plugin install plugin-doctor --marketplace RohithxGit21/plugin-doctor
```

Then run:

```
/plugin-doctor:check
```

Claude runs the report and sums up what is worth reviewing. The command runs
only when you type it.

## Use it as a script

```bash
python3 plugin_doctor.py
```

Both need Python 3.9 or later and the `claude` command. No other dependencies.

## What it reports

```
LISTED COST  upper estimate of tokens per session for skill and agent descriptions
   1,991  caveman@caveman
     641  ponytail@ponytail

HOOK COST  average per run, from your last 20 sessions with hooks
  tokens      ms   runs  event
   1,136     206     20  SessionStart  caveman@caveman

SAME NAME  skills and agents that more than one plugin ships
  code-reviewer: feature-dev@claude-plugins-official, pr-review-toolkit@claude-plugins-official
```

- **Listed cost** comes from `claude plugin details`.
- **Hook cost** is the text each hook added and the time it took. It also
  covers hooks in your user `settings.json`.
- **Same name** is a hint to look, not proof of a conflict. Plugins have their
  own namespaces, so both copies work.

## Limits

- Listed cost is an upper estimate. `claude plugin details` also counts skills
  that only you can run, and Claude Code can shorten long descriptions.
- Hook tokens are estimated at 4 characters per token.
- MCP tool schemas and module-based (`modules`) hooks are not measured.
- `a | b` means the plugins use the same command, so the cost belongs to one or
  both of them. `one of:` means the transcript does not name the plugin.
- Hooks in project settings are not matched to a name.
- It reads the output text of `claude plugin details` and the transcript
  format. Neither is a documented interface, so a Claude Code update can break it.

## Privacy

It reads transcripts in `~/.claude/projects` on your machine and prints only
counts and timings. It sends nothing, changes nothing, and never runs a hook.

## Test

```bash
python3 -m unittest
```

## License

[MIT](LICENSE)
