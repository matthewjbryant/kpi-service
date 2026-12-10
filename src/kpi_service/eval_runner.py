"""Score Claude against the 25 eval questions, with the real model and the local database.

Run it inside the api container, which has the Claude key and can reach the database:

    docker compose exec api python -m kpi_service.eval_runner
    docker compose exec api python -m kpi_service.eval_runner --model claude-sonnet-5-5

Costs real money: about 2p a run on Haiku, more on Sonnet. Exits with code 1 if the score
is below the pass mark, so it could gate a release.
"""

import argparse
import sys
import time
from functools import partial

from kpi_service.assistant import ask, claude_sender
from kpi_service.config import Settings
from kpi_service.dashboard_data import fetch_months
from kpi_service.db import get_engine
from kpi_service.evals import CASES, PASS_MARK, score
from kpi_service.limits import question_cost

# US dollars per million tokens, input and output, for the models you might compare
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00)}


def main() -> int:
    settings = Settings()
    parser = argparse.ArgumentParser(description="Score Claude against the eval questions.")
    parser.add_argument("--model", default=settings.claude_model)
    parser.add_argument("--only", type=int, help="run just this case number, 1 to 25")
    args = parser.parse_args()

    if settings.anthropic_api_key is None:
        print("KPI_ANTHROPIC_API_KEY isn't set, so there's nothing to evaluate.")
        return 2
    send = claude_sender(settings.anthropic_api_key.get_secret_value(), args.model)
    price_in, price_out = PRICES.get(
        args.model, (settings.price_input_per_mtok, settings.price_output_per_mtok)
    )
    cases = [CASES[args.only - 1]] if args.only else CASES

    passed, total_cost, total_seconds = 0, 0.0, 0.0
    with get_engine(settings.database_url).connect() as conn:
        fetch = partial(fetch_months, conn)
        for number, case in enumerate(cases, start=args.only or 1):
            started = time.perf_counter()
            answer = ask(case.question, send, fetch)
            seconds = time.perf_counter() - started
            ok, reason = score(case, answer, fetch)
            cost = question_cost(answer.input_tokens, answer.output_tokens, price_in, price_out)
            passed += ok
            total_cost += cost
            total_seconds += seconds
            mark = "PASS" if ok else "FAIL"
            print(f"{number:>2} {mark} {seconds:4.1f}s  {case.question}")
            print(f"        {reason}")
            if not ok:
                print(f"        answer: {answer.text}")

    print()
    print(f"Model: {args.model}")
    print(f"Score: {passed} out of {len(cases)}")
    print(f"Cost:  ${total_cost:.4f}, average {total_seconds / len(cases):.1f}s a question")
    if args.only:
        return 0
    return 0 if passed >= PASS_MARK else 1


if __name__ == "__main__":
    sys.exit(main())
