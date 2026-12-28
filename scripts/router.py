#!/usr/bin/env python3
"""router.py - resolve a content task to a model route from config/models.yaml.

Usage:
  from router import resolve
  route = resolve("draft")   # -> {base_url, model, api_key_env, effort}

Why: writer.py used to hardcode three DeepSeek ids. A model change is now a YAML
edit, and any OpenAI-compatible endpoint (local proxy or a remote provider)
can be named by adding a row. No Python edit to switch.

Exit codes: none, this is a library.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CONFIG = os.path.join(ROOT, "config", "models.yaml")


def _parse_yaml_lite(path):
    """Minimal parser for the fixed two-level shape in models.yaml (no PyYAML dep).

    Understands three sections: `default` (flat row), `tasks` (task -> row), and
    any other top-level name as a named provider block (e.g. `tokenharbor:`).
    """
    out = {"default": {}, "tasks": {}, "providers": {}}
    section = None
    task = None
    list_key = None  # the row a "  - item" line belongs to
    for raw in open(path, encoding="utf-8"):
        line = raw.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if line.strip().startswith("- ") and list_key is not None:
            # block list item ("    - tokenharbor/x") under the row that opened it
            row, key = list_key
            if not isinstance(row.get(key), list):
                row[key] = []
            row[key].append(line.strip()[2:].strip().strip('"').strip("'"))
            continue
        list_key = None
        key, _, val = line.strip().partition(":")
        val = val.strip().strip('"').strip("'")
        if indent == 0:
            if key == "default":
                section = "default"; task = None
            elif key == "tasks":
                section = "tasks"; task = None
            else:
                section = "provider"
                task = key
                out["providers"].setdefault(task, {})
        elif indent == 2 and section == "tasks":
            task = key
            out["tasks"].setdefault(task, {})
        elif indent == 2 and section == "default":
            if val == "":
                list_key = (out["default"], key)
            else:
                out["default"][key] = val
        elif indent == 2 and section == "provider" and task:
            if val == "":
                list_key = (out["providers"][task], key)
            else:
                out["providers"][task][key] = val
        elif indent >= 4 and task:
            if section == "tasks":
                if val == "":
                    list_key = (out["tasks"][task], key)
                else:
                    out["tasks"][task][key] = val
            elif section == "provider":
                if val == "":
                    list_key = (out["providers"][task], key)
                else:
                    out["providers"][task][key] = val
    return out


def _load():
    if not os.path.exists(CONFIG):
        return {"default": {}, "tasks": {}}
    return _parse_yaml_lite(CONFIG)


def resolve(task, track=None, model=None):
    cfg = _load()
    row = dict(cfg.get("default") or {})
    if track and isinstance(cfg.get("tasks", {}).get(track), dict):
        row.update(cfg["tasks"][track])
    if task and isinstance(cfg.get("tasks", {}).get(task), dict):
        row.update(cfg["tasks"][task])

    # An explicit model may be:
    #   "tokenharbor"            -> use that named provider block's model + endpoint
    #   "tokenharbor/<model>"    -> that provider's endpoint with that model id
    #   "<model-id>"             -> task row endpoint with the model id overridden
    providers = cfg.get("providers") or {}
    if model:
        name, _, mid = str(model).partition("/")
        if name in providers and mid:
            row.update(providers[name]); row["model"] = mid
        elif model in providers:
            row.update(providers[model])
        else:
            row["model"] = model
    if not row.get("model"):
        raise RuntimeError("no model route in config/models.yaml for task=%r track=%r" % (task, track))
    return row


def named_routes():
    """Every model name the config names, for validation in the chat bot."""
    cfg = _load()
    out = set()
    for row in [cfg.get("default") or {}] + list((cfg.get("tasks") or {}).values()) + list((cfg.get("providers") or {}).values()):
        if isinstance(row, dict) and row.get("model"):
            out.add(row["model"])
    for name in (cfg.get("providers") or {}):
        out.add(name)
    return out
