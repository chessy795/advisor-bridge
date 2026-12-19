"""Shared starting point, independent answers. No provider traffic from this module."""

import time


def shared(b, c, project, only, blind, providers=("agy", "claude")):
    # Provider-specific records must never become common via an intersection error.
    if blind:
        return b.cx.plan(c, project, "agy", True, only)
    pool = b.cx.catalog(c, project)
    keys = [k for k, v in pool.items() if v["audience"] == "both"] if only is None else only
    plans = [b.cx.plan(c, project, p, False, keys) for p in providers]
    b.check(all(x == plans[0] for x in plans), "Use shared records only for parallel work.")
    return plans[0]


def submit(b, d, entry):
    b.check(d.get("parallel_live"), "Use submit only for a live parallel run.")
    text = b.clean(entry, 24000)
    if "host_original" in d:
        b.check(d["host_original"] == text, "The independent host entry is already frozen.")
        return
    b.check(d["phase"] == "draft", "This pass is closed.")
    d["host_original"] = text
    d["posted"] = int(time.time())
    d["draft"][d["labels"]["host"] + "1"] = text


def lanes(b, c, d, visible):
    # In the host tool response hide answers until the host has posted.
    result = [
        dict(
            name=d["owner"],
            role="host",
            label=d["labels"]["host"] + "1",
            state="done"
            if "host_original" in d
            else ("stopped" if d["phase"] == "incomplete" else "working"),
            at=d.get("posted"),
            text=d.get("host_original", "") if visible else "",
        )
    ]
    for provider, key in d["jobs"]["draft"].items():
        turn = b.one(c, key)
        result.append(
            dict(
                name=b.hx.REG[provider]["short"],
                role=provider,
                id=key,
                label=d["labels"][provider] + "1",
                state=turn["state"],
                at=turn["updated"] if turn["state"] == "done" else None,
                text=(turn["answer"] or "") if visible else "",
            )
        )
    return sorted(result, key=lambda x: x["at"] or 10**12)


def update(b, c, d):
    if not d.get("parallel_live") or d["phase"] != "draft" or not d.get("host_original"):
        return False
    rows = lanes(b, c, d, True)
    if any(r["state"] != "done" for r in rows):
        return False
    d["draft"] = {r["label"]: r["text"] for r in rows}
    d["phase"] = "decide"
    return True


def show(b, c, d, out):
    if not d.get("parallel_live"):
        return
    ready = "host_original" in d
    rows = lanes(b, c, d, ready)
    out["independent"] = True
    out["host_posted"] = ready
    out["arrivals"] = [{k: v for k, v in row.items() if k != "text"} for row in rows]
    if d["phase"] == "draft":
        if ready:
            out["available"] = {
                row["name"]: row["text"]
                for row in rows
                if row["state"] == "done" and row["role"] != "host"
            }
        out["next"] = (
            "Launch pending approved previews together. Solve independently now, then submit your entry. Never read replies before submitting."
            if not ready
            else "Check status later. Completed work is available now. No extra passes."
        )
        if any(x["state"] == "inspect" for x in rows):
            out["blocker"] = (
                "One branch needs inspection. Preserve other returns and avoid resending."
            )
    elif d["phase"] == "decide":
        out["next"] = (
            "All answers received. Compare against the request and verify the useful differences. No peer review or scoring required."
        )
    if d["phase"] == "incomplete" and ready:
        out["available"] = {row["name"]: row["text"] for row in rows if row["state"] == "done"}
    out["shared_brief"] = d["shared_brief"]
    out["reference_scope"] = d["context"]["lane"]


def refresh(b, key):
    # This callback must never change job success or launch new work.
    council = b.council
    with b.connect() as c:
        row = b.one(c, key)
        if row["instruction"] != b.jobs.INSTRUCTION:
            return
        import json

        cid = json.loads(row["packet"]).get("council")
        if not cid:
            return
        d = council.get(c, cid)
        if not d.get("parallel_live"):
            return
        if update(b, c, d):
            council.save(c, d)
        council.board(b, c, d, council.present(b, c, d))
