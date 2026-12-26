"""Checks your keys and models: python scripts/check_providers.py

Sends one tiny request per configured model, so it uses a little real quota.
Add --list to print every model each key can see.
Exit code is 0 only if every role has at least one working model.
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from openai import OpenAIError  # noqa: E402

from repolens.db import Database  # noqa: E402
from repolens.llm import provider_check as check  # noqa: E402
from repolens.llm.limiter import RateLimiter  # noqa: E402
from repolens.settings import ROOT, find_shared_keys, load_settings  # noqa: E402


def count_requests(settings, results) -> None:
    """These requests use up daily quota too, so the router must know about them."""
    db = Database(ROOT / "data" / "repolens.db")
    limiter = RateLimiter(settings.config, db)
    for result in results.values():
        if result.status != "skipped":
            for scope, _ in limiter.scopes(result.name):
                db.add_usage(limiter.day(result.name), scope, requests=1, tokens=0)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check LLM providers and models.")
    parser.add_argument("--list", action="store_true", help="also print every model each key can see")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # old Windows consoles

    settings = load_settings()
    for names in find_shared_keys(settings):
        print(f"WARNING: {' and '.join(names)} hold the same key. One was pasted in the wrong place.\n")
    providers = list(settings.config.providers)
    with ThreadPoolExecutor(max_workers=len(providers)) as pool:
        checked = list(pool.map(lambda name: check.check_provider(settings, name), providers))

    results = {}
    print("PROVIDERS")
    for name, (model_results, note) in zip(providers, checked):
        print(f"  {name:<8} {note}")
        results.update({r.name: r for r in model_results})
    count_requests(settings, results)

    print("\nMODELS")
    for r in results.values():
        latency = f"{r.latency:.1f}s" if r.latency is not None else "-"
        listed = {True: "listed", False: "NOT LISTED", None: "-"}[r.listed]
        print(f"  {r.status:<8} {r.provider:<7} {r.model_id:<32} {latency:>6}  {listed:<10}  {r.detail}")
        for header, value in r.limit_headers.items():
            print(f"             {header}: {value}")

    print("\nROLES (first working model is used)")
    for role, names in settings.config.roles.items():
        working = [n for n in names if results[n].status == "ok"]
        print(f"  {role:<11} {' -> '.join(names):<46} {'uses ' + working[0] if working else 'NO WORKING MODEL'}")

    if args.list:
        for name in providers:
            if settings.why_unusable(name):
                continue
            try:
                models = sorted(check.list_models(check.make_client(settings, name)))
            except OpenAIError:
                continue  # already reported above
            print(f"\n{name.upper()} MODELS\n  " + "\n  ".join(models))

    broken = check.roles_without_model(settings, results)
    print(f"\nResult: {'every role has a working model' if not broken else 'no working model for ' + ', '.join(broken)}")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
