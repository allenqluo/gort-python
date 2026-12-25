"""Run a legacy input using the Python solver."""

import argparse
from . import read_input, run_gort, write_output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Legacy gort.in file")
    parser.add_argument("output", help="Destination six-column gort.out file")
    parser.add_argument("--precision", choices=("double", "single"), default="double",
                        help="double = Fortran -fdefault-real-8; single = Fortran default real")
    args = parser.parse_args()
    write_output(args.output, run_gort(read_input(args.input), precision=args.precision))


if __name__ == "__main__":
    main()
