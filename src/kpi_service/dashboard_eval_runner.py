"""Score Claude's dashboard designs against the checklist, with real models and local data.

Run it inside the api container, which has the Claude key and can reach the database:

    docker compose exec api python -m kpi_service.dashboard_eval_runner
    docker compose exec api python -m kpi_service.dashboard_eval_runner --model claude-haiku-5-5

Costs real money: about 20p a run on Sonnet. Exits with code 1 below the pass mark.
"""

import argparse
import sys
import time
from functools import partial

from kpi_service.assistant import claude_sender
from kpi_service.config import Settings
from kpi_service.dashboard_data import fetch_months
from kpi_service.dashboard_evals import CASES, PASS_MARK, claude_judge, score
from kpi_service.dashboards import DASHBOARD_PROMPT, DASHBOARD_TOOLS, design
from kpi_service.db import get_engine
from kpi_service.limits import question_cost

# US dollars per million tokens, input and output, for the models you might compare
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00)}


def main() -> int:
    settings = Settings()
    parser = argparse.ArgumentParser(description="Score Claude's dashboard designs.")
    parser.add_argument("--model", default=settings.dashboard_model)
    parser.add_argument("--judge", default=settings.claude_model)
    parser.add_argument("--only", type=int, help="run just this case number, 1 to 10")
    args = parser.parse_args()

    if settings.anthropic_api_key is None:
        print("KPI_ANTHROPIC_API_KEY isn't set, so there's nothing to evaluate.")
        return 2
    key = settings.anthropic_api_key.get_secret_value()
    send = claude_sender(
        key, args.model, system=DASHBOARD_PROMPT, tools=DASHBOARD_TOOLS, max_tokens=2048
    )
    judge = claude_judge(key, args.judge)
    price_in, price_out = PRICES.get(
        args.model,
        (settings.dashboard_price_input_per_mtok, settings.dashboard_price_output_per_mtok),
    )
    cases = [CASES[args.only - 1]] if args.only else CASES

    passed, total_cost, total_seconds = 0, 0.0, 0.0
    with get_engine(settings.database_url).connect() as conn:
        fetch = partial(fetch_months, conn)
        for number, case in enumerate(cases, start=args.only or 1):
            started = time.perf_counter()
            result = design(case.request, send, fetch)
            seconds = time.perf_counter() - started
            ok, reason = score(case, result.spec, judge)
            cost = question_cost(result.input_tokens, result.output_tokens, price_in, price_out)
            passed += ok
            total_cost += cost
            total_seconds += seconds
            mark = "PASS" if ok else "FAIL"
            print(f"{number:>2} {mark} {seconds:4.1f}s  {case.request}")
            print(f"        {reason}")
            if not ok and result.spec is not None:
                print(f"        design: {result.spec.model_dump_json()}")

    print()
    print(f"Model: {args.model}, judged by {args.judge}")
    print(f"Score: {passed} out of {len(cases)}")
    print(f"Cost:  ${total_cost:.4f} for the designs, average {total_seconds / len(cases):.1f}s")
    if args.only:
        return 0
    return 0 if passed >= PASS_MARK else 1


if __name__ == "__main__":
    sys.exit(main())
