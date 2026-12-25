"""Compatibility with the legacy gort.in and six-column gort.out interface."""

from dataclasses import astuple
from pathlib import Path
import numpy as np

from .solver import GortInput


def read_input(path):
    """Read the list-directed legacy input without executing a model."""
    records = [line.split("!")[0].strip() for line in Path(path).read_text().splitlines()]
    records = [line for line in records if line]
    if not records:
        raise ValueError("Input contains no profile count")
    count = int(records[0])
    if count < 1 or len(records) != count + 1:
        raise ValueError("Profile count does not match the input records")
    profiles = []
    for record in records[1:]:
        parts = record.replace(",", " ").replace("D", "E").replace("d", "e").split()
        if len(parts) != 12:
            raise ValueError("Each profile requires 11 real values and one integer PFT")
        profiles.append(GortInput(*map(float, parts[:11]), int(parts[11])))
    return profiles


def write_input(path, inputs):
    """Write full precision input records in the original field order."""
    profiles = [inputs] if isinstance(inputs, GortInput) else list(inputs)
    if not profiles:
        raise ValueError("At least one profile is required")
    lines = [str(len(profiles))]
    for p in profiles:
        p.validate()
        values = astuple(p)
        lines.append(" ".join(f"{v:.17g}" for v in values[:-1]) + f" {values[-1]}")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_output(path, result):
    """Write the original six-column (unclumped) selection, at higher precision.

    Header includes count/dz, G and gamma; undefined endpoint is written as nan.
    Use GortResult directly for both clumping columns and its validity mask.
    """
    with Path(path).open("w", encoding="utf-8") as stream:
        stream.write(f"{len(result.height_levels)} {result.dz:.17g}\n")
        stream.write("G: " + " ".join(f"{v:.17g}" for v in result.G) + "\n")
        stream.write("gamma: " + " ".join(f"{v:.17g}" for v in result.gamma) + "\n")
        np.savetxt(stream, np.column_stack((result.height_levels, result.fp, result.efp,
                   result.pgap[:, 0], result.dpdz[:, 0], result.wvfm[:, 0])), fmt="%.17g")
