"""Register (or update) a participant. IDs and emails go to DynamoDB only — never into git.

  AWS_PROFILE=444138913354_AWSAdministratorAccess AWS_REGION=us-east-1 \
    .venv/bin/python -m scripts.setup_people --key clayton --name Clayton --divisor 12000 --order 0 \
      --slack-user U0123 --email someone@example.com
"""

from __future__ import annotations

import argparse

from scripts._stack import use_stack


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--divisor", type=int, required=True, help="daily step goal (score = weekly steps ÷ this)")
    ap.add_argument("--order", type=int, default=0)
    ap.add_argument("--slack-user")
    ap.add_argument("--email", action="append", default=[])
    a = ap.parse_args()
    use_stack()
    from stepchallenge import people

    old = people.get(a.key)
    p = people.Person(key=a.key, name=a.name, divisor=a.divisor, order=a.order,
                      slack_user_id=a.slack_user or (old.slack_user_id if old else None),
                      emails=tuple(e.lower() for e in a.email) or (old.emails if old else ()))
    people.put(p)
    print(f"saved {p.key} ({p.name}), goal {p.divisor:,}/day, slack={'set' if p.slack_user_id else 'unset'}, "
          f"emails={len(p.emails)}")


if __name__ == "__main__":
    main()
