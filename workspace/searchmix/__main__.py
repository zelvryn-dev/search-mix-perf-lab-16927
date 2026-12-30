"""Module entrypoint.

With no arguments, or one integer seed argument, this prints the
seeded smoke search as one JSON line. Named subcommands route to
the CLI in searchmix.cli.
"""
import sys

from .cli import main

if __name__ == "__main__":
    argv = sys.argv[1:]
    if argv and argv[0].isdigit():
        argv = ["--seed", argv[0]] + argv[1:]
    raise SystemExit(main(argv))
