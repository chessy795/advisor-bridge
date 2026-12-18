"""Direct subscription CLIs for Advisor. No browser, remote relay or API fallback."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

MODELS = {
    k: os.environ.get("ADVISOR_" + k.upper() + "_MODEL") or k + "-default"
    for k in ("agy", "claude")
}


def model_args(provider):
    model = MODELS[provider]
    if model == provider + "-default":
        return []
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/-]{0,99}", model):
        raise ValueError("Invalid model ID")
    return ["--model", model]


def executable(name):
    if os.name == "nt":
        paths = {
            "agy": Path.home() / "AppData/Local/agy/bin/agy.exe",
            "claude": Path.home()
            / "AppData/Roaming/npm/node_modules/@anthropic-ai/claude-code/bin/claude.exe",
        }
        if paths[name].is_file():
            return str(paths[name])
    path = shutil.which(name)
    if not path or (os.name == "nt" and not path.lower().endswith(".exe")):
        raise ValueError("Native subscription CLI unavailable")
    return str(Path(path).resolve())


def config(provider, instruction, text):
    if provider == "agy":
        return [
            executable("agy"),
            "--no-server",
            "--disable-slash-commands",
            "--sandbox",
            "--mode",
            "plan",
            *model_args(provider),
            "--output-format",
            "json",
            "--print",
            text,
        ], None
    if provider != "claude":
        raise ValueError("Unknown provider")
    return [
        executable("claude"),
        "-p",
        *model_args(provider),
        "--no-session-persistence",
        "--tools",
        "",
        "--strict-mcp-config",
        "--setting-sources",
        "project",
        "--system-prompt",
        instruction,
        "--output-format",
        "json",
    ], text


def check_plan(provider, binary, cwd):
    if provider == "agy":
        keys = (
            "GEMINI_API_KEY",
            "GOOGLE_API_KEY",
            "GOOGLE_GENAI_USE_VERTEXAI",
            "GOOGLE_APPLICATION_CREDENTIALS",
        )
        args = ["usage", "--json"]
    else:
        keys = (
            "ANTHROPIC_API_KEY",
            "ANTHROPIC_AUTH_TOKEN",
            "ANTHROPIC_BASE_URL",
            "CLAUDE_CODE_USE_BEDROCK",
            "CLAUDE_CODE_USE_VERTEX",
            "CLAUDE_CODE_USE_FOUNDRY",
        )
        args = ["auth", "status", "--json"]
    if any(os.environ.get(k) for k in keys):
        raise ValueError("Alternative billing route configured")
    r = subprocess.run(
        [binary, *args],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf8",
        timeout=45,
    )
    if r.returncode:
        raise ValueError("Subscription status unavailable")
    obj = json.loads(r.stdout)
    if provider == "agy":
        if obj.get("status") != "SUCCESS" or "Gemini Models" not in str(obj.get("response", "")):
            raise ValueError("Cannot verify Gemini quota")
    elif not (
        obj.get("loggedIn")
        and obj.get("authMethod") == "claude.ai"
        and obj.get("apiProvider") == "firstParty"
        and obj.get("subscriptionType")
    ):
        raise ValueError("Cannot verify Claude subscription")


def extract(provider, stdout):
    obj = json.loads(stdout)
    if not isinstance(obj, dict) or obj.get("is_error") or obj.get("error"):
        raise ValueError("Provider error")
    if provider == "agy":
        if str(obj.get("status", "")).upper() != "SUCCESS":
            raise ValueError("AGY error")
        result = obj.get("response") or obj.get("result") or obj.get("text")
    else:
        if obj.get("subtype") != "success":
            raise ValueError("Claude error")
        result = obj.get("result")
    ids = list((obj.get("modelUsage") or {}).keys())
    ids.extend(obj[k] for k in ("model", "modelId", "model_id") if obj.get(k))
    wanted = MODELS[provider]
    if any(
        not isinstance(k, str) or not re.fullmatch(r"[a-zA-Z0-9._/-]{1,128}", k) for k in ids
    ) or (
        model_args(provider)
        and any(not re.fullmatch(re.escape(wanted) + r"(?:-\d{8})?", k) for k in ids)
    ):
        raise ValueError("Unexpected model")
    if not isinstance(result, str) or not result.strip():
        raise ValueError("Empty reply")
    return result.strip(), ids


def request(provider, instruction, text, detailed):
    with tempfile.TemporaryDirectory(prefix="advisor-") as tmp:
        cmd, body = config(provider, instruction, text)
        check_plan(provider, cmd[0], tmp)
        r = subprocess.run(
            cmd,
            cwd=tmp,
            input=body,
            stdin=subprocess.DEVNULL if body is None else None,
            capture_output=True,
            timeout=1200 if detailed else 210,
            encoding="utf8",
        )
        if r.returncode:
            raise ValueError("Provider unavailable")
        answer, reported = extract(provider, r.stdout)
        return answer, dict(
            provider=provider,
            cli="agy" if provider == "agy" else "claude",
            requested=MODELS[provider],
            reported=reported or None,
            packet_sha256=hashlib.sha256(text.encode()).hexdigest(),
        )
