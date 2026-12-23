"""The gaiad command."""

import argparse

from gaian_calendar import GaianDate

from . import __version__


def main(argv=None):
    parser = argparse.ArgumentParser(prog="gaiad", description="Tools for the Gaiad and the Gaian calendar.")
    parser.add_argument("--version", action="version", version=f"gaiad {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("date", help="print today's Gaian date")
    parser.parse_args(argv)
    print(GaianDate.today().format("WWWW, MMMM d, yyyy GE"))


if __name__ == "__main__":
    main()
