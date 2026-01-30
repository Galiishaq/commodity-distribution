"""
Management commands for the Commodity Distribution system.

Usage:
    python -m distribution.management seed_admin <name> <email> <password>

Example:
    python -m distribution.management seed_admin "System Admin" admin@quantumgh.com changeme123
"""
import asyncio
import sys

from distribution.bootstrap import bootstrap
from distribution.domain import commands
from distribution.service_layer import handlers


async def seed_admin(name: str, email: str, password: str) -> None:
    container = bootstrap()
    try:
        results = await container.bus.handle(
            commands.RegisterOperator(name, email, password, role="admin")
        )
    except handlers.DuplicateEmail:
        print(f"Error: an operator with email '{email}' already exists.")
        sys.exit(1)
    op = results[0]
    print(f"Admin created successfully.")
    print(f"  ID:    {op.id}")
    print(f"  Name:  {op.name}")
    print(f"  Email: {op.email}")
    print(f"  Role:  {op.role}")
    print(f"\nLog in via POST /operators/login to obtain a JWT token.")


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    command = sys.argv[1]

    if command == "seed_admin":
        if len(sys.argv) != 5:
            print("Usage: python -m distribution.management seed_admin <name> <email> <password>")
            sys.exit(1)
        asyncio.run(seed_admin(sys.argv[2], sys.argv[3], sys.argv[4]))
    else:
        print(f"Unknown command: {command}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
