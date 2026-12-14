#!/usr/bin/env python3
"""Report what your enabled Claude Code plugins cost and where they overlap."""
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CONFIG = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
SESSIONS = 20
# Plain (non-JSON) stdout reaches the model only for these events.
PLAIN_TEXT_EVENTS = {"SessionStart", "UserPromptSubmit"}
UNKNOWN = "(transcript does not say which hook)"


def claude(*args):
    result = subprocess.run(["claude", "plugin", *args], capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"claude plugin {args[0]} failed")
    return result.stdout


def parse_details(text):
    """Return (always-on tokens or None, component names, has MCP servers)."""
    tokens = re.search(r"Always-on:\s*[~<]?\s*([\d,.]+)(k?) tok", text)
    names = set()
    for line in re.findall(r"^  (?:Skills|Agents) \(\d+\)[ \t]+(.+)$", text, re.M):
        names.update(name.strip() for name in line.split(","))
    mcp = re.search(r"MCP servers \([1-9]", text) is not None
    if not tokens:
        return None, names, mcp
    value = float(tokens[1].replace(",", "")) * (1000 if tokens[2] else 1)
    return round(value), names, mcp


def hook_labels(config):
    """Return {(event, label)}: transcripts record a hook's statusMessage or its command."""
    labels = set()
    for event, groups in config.items():
        if not isinstance(groups, list):
            continue
        for hook in (h for g in groups if isinstance(g, dict) for h in g.get("hooks", [])):
            command = " ".join([hook.get("command", ""), *hook.get("args", [])])
            labels.update((event, label) for label in (command, hook.get("statusMessage")) if label)
    return labels


def plugin_hook_labels(root):
    root = Path(root)
    sources = [root / "hooks" / "hooks.json"]
    manifest = root / ".claude-plugin" / "plugin.json"
    if manifest.exists():
        declared = json.loads(manifest.read_text()).get("hooks", [])
        for item in declared if isinstance(declared, list) else [declared]:
            sources.append(root / item if isinstance(item, str) else item)
    labels = set()
    for source in sources:
        if isinstance(source, Path):
            if not source.exists():
                continue
            source = json.loads(source.read_text())
        labels |= hook_labels(source.get("hooks", source))
    return labels


def injected_text(record):
    """Return the text a hook run added to the model's context."""
    stdout = record.get("stdout") or ""
    try:
        output = json.loads(stdout)
    except ValueError:
        return stdout if record.get("hookEvent") in PLAIN_TEXT_EVENTS else ""
    specific = output.get("hookSpecificOutput") if isinstance(output, dict) else None
    return (specific or {}).get("additionalContext") or ""


def hook_records(path):
    with open(path, encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if '"hook_success"' not in line and '"hook_additional_context"' not in line:
                continue
            try:
                record = json.loads(line).get("attachment")
            except ValueError:
                continue  # a live session can end in a half-written line
            if isinstance(record, dict) and record.get("type") in ("hook_success", "hook_additional_context"):
                yield record


def context_owner(record, owners):
    """Name the source of a context record, which carries no command to match on."""
    kinds = record.get("hookKinds") or []
    named = sorted(k.split()[-1] for k in kinds if "@" in k)
    if named:
        return " | ".join(named)
    if "DesktopHookText" in kinds:
        return "Claude desktop app"
    event = record.get("hookEvent")
    candidates = sorted({name for (e, _), names in owners.items() if e == event for name in names})
    return "one of: " + ", ".join(candidates) if candidates else UNKNOWN


def measure_hooks(transcripts, owners):
    """Return {(event, owner): [runs, characters, milliseconds]} and the sessions used."""
    stats = defaultdict(lambda: [0, 0, 0])
    used = 0
    for path in transcripts:
        records = list(hook_records(path))
        used += bool(records)
        # Some events log both record types for the same text: count it once.
        timed = {r.get("hookEvent") for r in records if r["type"] == "hook_success"}
        for record in records:
            event = record.get("hookEvent")
            if record["type"] == "hook_success":
                names = owners.get((event, record.get("command")))
                owner = " | ".join(sorted(names)) if names else UNKNOWN
                chars = len(injected_text(record))
            elif event not in timed:
                owner = context_owner(record, owners)
                chars = sum(map(len, record.get("content") or []))
            else:
                continue
            row = stats[event, owner]
            row[0] += 1
            row[1] += chars
            row[2] += record.get("durationMs") or 0
        if used == SESSIONS:
            break
    return stats, used


def find_overlaps(components):
    """Return {component name: plugins} for names that more than one plugin ships."""
    plugins = defaultdict(set)
    for plugin, names in components.items():
        for name in names:
            plugins[name].add(plugin)
    return {name: sorted(p) for name, p in sorted(plugins.items()) if len(p) > 1}


def main():
    try:
        enabled = {p["id"]: p for p in json.loads(claude("list", "--json")) if p["enabled"]}
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        sys.exit(f"Cannot list plugins: {error}")

    def inspect(plugin_id):
        try:
            return parse_details(claude("details", plugin_id))
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            print(f"warning: {plugin_id}: {error}", file=sys.stderr)
            return None, set(), False

    with ThreadPoolExecutor(8) as pool:
        details = dict(zip(enabled, pool.map(inspect, enabled)))

    owners = defaultdict(set)
    sources = {i: p["installPath"] for i, p in enabled.items() if "installPath" in p}
    sources["settings.json"] = CONFIG / "settings.json"
    for name, path in sources.items():
        try:
            if name == "settings.json":
                labels = hook_labels(json.loads(path.read_text()).get("hooks", {})) if path.exists() else ()
            else:
                labels = plugin_hook_labels(path)
        except (OSError, ValueError) as error:
            print(f"warning: {name}: cannot read hooks: {error}", file=sys.stderr)
            continue
        for label in labels:
            owners[label].add(name)

    print("LISTED COST  upper estimate of tokens per session for skill and agent descriptions")
    for plugin_id, (tokens, _, mcp) in sorted(details.items(), key=lambda d: -(d[1][0] or 0)):
        if tokens == 0 and not mcp:
            continue
        shown = "?" if tokens is None else f"{tokens:,}"
        print(f"{shown:>8}  {plugin_id}{'  + MCP tools, not counted' if mcp else ''}")
    print(f"{sum(d[0] or 0 for d in details.values()):>8,}  TOTAL")

    transcripts = sorted((CONFIG / "projects").glob("*/*.jsonl"), key=lambda p: -p.stat().st_mtime)
    stats, used = measure_hooks(transcripts, owners)
    print(f"\nHOOK COST  average per run, from your last {used} sessions with hooks")
    print(f"{'tokens':>8} {'ms':>7} {'runs':>6}  event")
    for (event, owner), (runs, chars, ms) in sorted(
        stats.items(), key=lambda s: (s[0][0], -s[1][1] / s[1][0])
    ):
        # shortcut: 4 characters per token, use a real tokenizer if exact counts matter
        print(f"{chars / runs / 4:>8,.0f} {f'{ms / runs:,.0f}' if ms else '-':>7} {runs:>6}  {event}  {owner}")

    print("\nSAME NAME  skills and agents that more than one plugin ships")
    for name, plugins in find_overlaps({p: d[1] for p, d in details.items()}).items():
        print(f"  {name}: {', '.join(plugins)}")


if __name__ == "__main__":
    main()
