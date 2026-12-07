#!/usr/bin/env python3
"""Windfield Studio: read an order from a GitHub issue (or a manual run), check it and plan it.

Reads environment variables BODY (issue text with a ```json block), INPUT (order JSON from a manual run),
NUM (issue number) and RUNID. Writes order.json and summary.md, and sets the step outputs
id, dirs (JSON list), hours and est (JSON map: direction -> estimated hours,
put in each run job's name so the Studio page can show progress). Exits 1 with the reason in summary.md if the order can't run.
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studio_build as sb  # noqa: E402

PAGE = "https://nornirsea.github.io/nornir-les/studio/app/"


def out(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    lines = "".join(f"{k}={v}\n" for k, v in kv.items())
    if path:
        open(path, "a").write(lines)
    else:
        print(lines, end="")


INDEX = "studio/orders/index.json"


def main():
    num, body, inp = os.environ.get("NUM", ""), os.environ.get("BODY", ""), os.environ.get("INPUT", "")
    try:
        if inp.strip():
            raw = json.loads(inp)
            oid = f"d{os.environ.get('RUNID', '0')}"
        else:
            m = re.search(r"```json\s*(\{.*?\})\s*```", body, re.S)
            if not m:
                raise ValueError("no ```json block with the order in the issue text")
            raw = json.loads(m.group(1))
            oid = f"o{int(num)}"
        # "add_to": extra wind directions for a model already made; the results go into that model
        add = raw.get("add_to")
        if add is not None:
            add = str(add)
            if not re.fullmatch(r"[od][0-9]{1,20}", add):
                raise ValueError("bad model id to add to")
            try:
                known = {o["id"]: o for o in json.load(open(INDEX))["orders"]}
            except (OSError, ValueError):
                known = {}
            if add not in known:
                raise ValueError(f"no model {add} to add directions to")
            raw["bbox"], oid = known[add]["bbox"], add       # same area as the model, whatever the page sent
        raw["id"] = oid
        order = sb.check_order(raw)
        order["issue"] = int(num) if num.strip() else None
        # the order's id in the Nornir accounts database (a UUID), if it came from a signed-in person
        ref = raw.get("ref")
        if ref is not None:
            if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", str(ref)):
                raise ValueError("bad account order id")
            order["ref"] = str(ref)
        plan = sb.plan(order)
    except (ValueError, json.JSONDecodeError) as ex:
        open("summary.md", "w").write(f"**Order not accepted:** {ex}\n\nMake a new order on the [Studio page]({PAGE}).\n")
        print("order not accepted:", ex)
        sys.exit(1)
    json.dump(order, open("order.json", "w"), indent=1)
    hmax = max(p["hours"] for p in plan)
    rows = "\n".join(f"| {p['direction']}° | {p['dx']:g} m | {p['nx']} × {p['ny']} | ~{p['hours']:.1f} h |" for p in plan)
    open("summary.md", "w").write(
        f"**Order accepted** (`{oid}`): {order['name']}\n\n"
        f"| Wind from | Grid | Cells | Compute |\n|---|---|---|---|\n{rows}\n\n"
        f"The directions run side by side; expect the result in about {hmax + 0.5:.0f} h "
        f"(longer if the area is mountainous). It will appear under **My models** on the [Studio page]({PAGE}).\n\n"
        "_Untuned model: neutral air, free world-wide terrain and land-cover data. "
        "Terrain beyond the model edges is left out._\n")
    est = {str(p["direction"]): round(p["hours"], 1) for p in plan}
    out(id=oid, dirs=json.dumps(order["directions"]), hours=f"{hmax:.1f}", est=json.dumps(est, separators=(",", ":")))
    print(open("summary.md").read())


if __name__ == "__main__":
    main()
