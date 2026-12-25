"""Translate model/gort_lidar.f90; preserve its defined equations, grids and operation order.

Column 0 is unclumped, column 1 is clumped. The legacy unassigned single-profile
waveform endpoint is represented by NaN.

``precision="double"`` (default) evaluates in float64, matching the Fortran
compiled with ``-fdefault-real-8``. ``precision="single"`` evaluates every
operation in float32, matching the Fortran as written (default ``real``), which
is how a plain ``gfortran gort_lidar.f90`` build behaves. In both modes the
arithmetic follows the Fortran's left-to-right order, including the sequential
``sum`` in the transmittance and the averaging of optical coefficients, so that
results agree to the last bit apart from libm (exp/cos/tan) rounding.
See README.md for the valid domain and explicit departures from undefined behavior.
"""

from dataclasses import dataclass, fields
from decimal import Context, Decimal
from numbers import Integral
from types import SimpleNamespace
import math

import numpy as np

# Preserve the source literal rather than substituting numpy.pi.
PI = 3.14159265
_XL = (0.01, 0.01, 0.01, 0.10, 0.10, 0.01, 0.25, 0.25,
       0.01, 0.25, 0.25, -0.30, -0.30, -0.30, -0.30, -0.30)
PRECISIONS = {"double": np.float64, "single": np.float32}
_REAL_FIELDS = ("dens_tree", "dens_foliage", "h1", "h2", "dz", "horz_radius",
                "vert_radius", "zenith", "rhol", "taul", "rhos")


@dataclass(frozen=True)
class GortInput:
    """One statistical crown profile, in the original Fortran input order.

    Densities: m^-2 (trees), m^-1 (foliage). Heights/radii/dz: metres.
    Zenith: degrees. Optical coefficients: dimensionless. PFT: CLM 1–16.
    taul is retained for input compatibility; the source solver does not use it.
    """

    dens_tree: float
    dens_foliage: float
    h1: float
    h2: float
    dz: float
    horz_radius: float
    vert_radius: float
    zenith: float
    rhol: float
    taul: float
    rhos: float
    pft: int

    def validate(self):
        if not all(math.isfinite(getattr(self, f.name)) for f in fields(self)):
            raise ValueError("All GORT inputs must be finite")
        if isinstance(self.pft, bool) or not isinstance(self.pft, Integral) or not 1 <= self.pft <= 16:
            raise ValueError("pft must be an integer from 1 to 16")
        if self.dens_tree < 0 or self.dens_foliage <= 0:
            raise ValueError("dens_tree must be nonnegative and dens_foliage positive")
        if not 0 < self.h1 < self.h2:
            raise ValueError("Crown-center bounds must satisfy 0 < h1 < h2")
        if min(self.dz, self.horz_radius, self.vert_radius, self.rhol, self.rhos) <= 0:
            raise ValueError("dz, crown radii, rhol and rhos must be positive")
        if not 0 <= self.zenith < 90:
            raise ValueError("zenith must satisfy 0 <= zenith < 90 degrees")


@dataclass
class GortResult:
    """Defined solver outputs. fp already includes G, matching the Fortran.

    G and gamma have one entry per input profile. pgap/dpdz/wvfm have shape
    (height, 2): unclumped then clumped. waveform_defined flags defined rows.
    Arrays have the working dtype (float64 or float32) given by ``precision``.
    """

    height_levels: np.ndarray
    G: np.ndarray
    gamma: np.ndarray
    fp: np.ndarray
    efp: np.ndarray
    pgap: np.ndarray
    dpdz: np.ndarray
    wvfm: np.ndarray
    waveform_defined: np.ndarray
    dz: float
    precision: str = "double"


def _cast(p, R):
    """Profile values rounded to the working precision, as Fortran reads them."""
    q = SimpleNamespace(**{name: R(getattr(p, name)) for name in _REAL_FIELDS})
    q.pft = p.pft
    if not q.h1 < q.h2:
        raise ValueError("h1 and h2 are equal at the requested precision")
    return q


_EXACT = Context(prec=40)


def _sin_cos_exact(x):
    """sin and cos of a float, to about 40 significant digits (|x| <= pi/2 here)."""
    x = Decimal(x)
    x2 = _EXACT.multiply(x, x)
    sin = term = x
    k = 1
    while abs(term) > Decimal("1e-45"):
        term = _EXACT.divide(_EXACT.multiply(-term, x2), (2 * k) * (2 * k + 1))
        sin = _EXACT.add(sin, term); k += 1
    cos = term = Decimal(1)
    k = 1
    while abs(term) > Decimal("1e-45"):
        term = _EXACT.divide(_EXACT.multiply(-term, x2), (2 * k - 1) * (2 * k))
        cos = _EXACT.add(cos, term); k += 1
    return sin, cos


def _libm(func, x, R):
    """exp/cos/tan rounded to the working precision.

    The platform math library may be 1 ulp off (the Windows CRT is), whereas
    gfortran's exp/cos/tan were found to be correctly rounded on the tested
    inputs. Therefore float64 values are evaluated to 40 significant digits and
    rounded once. float32 values are evaluated in float64 and rounded, which
    models a correctly rounded expf/cosf/tanf.
    """
    if R is np.float64:
        if func is math.exp:
            return R(float(_EXACT.exp(Decimal(float(x)))))
        sin, cos = _sin_cos_exact(float(x))
        if func is math.cos:
            return R(float(cos))
        if func is math.tan:
            return R(float(_EXACT.divide(sin, cos)))
    return R(func(float(x)))


def _radius(x, R):
    return x * R(PI) / R(180)


def _height_grid(low, high, dz, R):
    """get_height_level/get_convolute_height_level, including the source rounding."""
    quotient = (high - low) / dz
    ceiling = math.ceil(quotient)
    count = ceiling if R(ceiling) - quotient > R(0.999) else ceiling + 1
    if count < 2:
        raise ValueError("The source grid rule yields fewer than two height levels")
    height = low + dz * np.arange(count, dtype=R)
    height[-1] = high
    return height


def _get_G(q, R):
    chil = min(max(R(_XL[q.pft - 1]), R(-0.4)), R(0.6))
    if abs(chil) <= R(0.01):
        chil = R(0.01)
    phi1 = R(0.5) - R(0.633) * chil - R(0.330) * chil * chil
    phi2 = R(0.877) * (R(1) - R(2) * phi1)
    return phi1 + phi2 * _libm(math.cos, q.zenith * R(PI) / R(180), R)


def _clump(q, G, R):
    t = _libm(math.tan, _radius(q.zenith, R), R)
    a = t * t
    b = q.vert_radius / q.horz_radius
    b = b * b
    c = np.sqrt((R(1) + a) / (R(1) + a * b))
    tr = G * q.dens_foliage * q.horz_radius * c
    d = (R(1) - (R(2) * tr + R(1)) * _libm(math.exp, -(R(2) * tr), R)) / (R(2) * tr * tr)
    return R(3) * (R(1) - d) / (R(4) * tr)


def _foliage_profile(q, z, R):
    """get_foliage_profile and height_function1–4, before multiplication by G."""
    h1, h2, b = q.h1, q.h2, q.vert_radius
    tmp = q.dens_tree * q.dens_foliage * R(PI) * (q.horz_radius * q.horz_radius)
    jh11 = h1 - b
    if jh11 < 0:
        jh11 = R(0)
    jh12 = h1 + b
    jh21 = h2 - b
    if jh21 < 0:
        jh21 = R(0)
    jh22 = h2 + b
    hdif = h2 - h1
    xx = np.zeros_like(z)
    if jh12 < jh21:
        lower = (z >= jh11) & (z <= jh12)
        middle = (z > jh12) & (z <= jh21)
        upper = (z > jh21) & (z <= jh22)
        xx[middle] = R(4) / R(3) * b / hdif                       # height_function3
    else:
        lower = (z >= jh11) & (z <= jh21)
        middle = (z > jh21) & (z <= jh12)
        upper = (z > jh12) & (z <= jh22)
        zz = z[middle]                                            # height_function4
        xx[middle] = R(1) - (hdif * hdif + R(3) * (zz - h1) * (zz - h2)) / (R(3) * (b * b))
    zz = z[lower]                                                 # height_function1
    t = b + zz - h1
    xx[lower] = t * t * (R(2) * b + h1 - zz) / (R(3) * hdif * (b * b))
    zz = z[upper]                                                 # height_function2
    t = b + h2 - zz
    xx[upper] = t * t * (R(2) * b + zz - h2) / (R(3) * hdif * (b * b))
    return tmp * xx


def _interpolate(height_in, values, height_out):
    """Source nearest-bracket linear interpolation with endpoint extension."""
    output = np.empty_like(height_out)
    for i, h in enumerate(height_out):
        if h <= height_in[0]:
            output[i] = values[0]
        elif h >= height_in[-1]:
            output[i] = values[-1]
        else:
            delta = height_in - h
            closest = int(np.argmin(np.abs(delta)))
            left = closest - 1 if delta[closest] > 0 else closest
            right = left + 1
            output[i] = values[left] + (h - height_in[left]) * (
                values[right] - values[left]) / (height_in[right] - height_in[left])
    return output


def _transmittance(f, dz, cosine, R):
    """Function T: exp(-sum(fp(i:N))*dz/cos), with Fortran's left-to-right sum."""
    out = np.empty(len(f), dtype=R)
    for i in range(len(f)):
        total = np.cumsum(f[i:], dtype=R)[-1]  # sequential, unlike pairwise np.sum
        out[i] = _libm(math.exp, -total * dz / cosine, R)
    return out


def run_gort(inputs, precision="double"):
    """Evaluate one GortInput or a nonempty sequence of profiles.

    A sequence of length one uses the single-profile equations. Combined profiles
    must share a zenith angle. The final single-profile waveform row is NaN and
    waveform_defined[-1] is False, because the source does not assign that row.
    precision: "double" (float64, = Fortran -fdefault-real-8) or "single"
    (float32, = Fortran default real).
    """
    if precision not in PRECISIONS:
        raise ValueError(f"precision must be one of {sorted(PRECISIONS)}")
    R = PRECISIONS[precision]
    profiles = [inputs] if isinstance(inputs, GortInput) else list(inputs)
    if not profiles:
        raise ValueError("At least one profile is required")
    for p in profiles:
        p.validate()
    if any(p.zenith != profiles[0].zenith for p in profiles):
        raise ValueError("All profiles must have the same zenith angle")
    qs = [_cast(p, R) for p in profiles]
    G = np.array([_get_G(q, R) for q in qs], dtype=R)
    gamma = np.array([_clump(q, g, R) for q, g in zip(qs, G)], dtype=R)
    heights = [_height_grid(R(0), q.h2 + q.vert_radius, q.dz, R) for q in qs]
    fps = [g * _foliage_profile(q, z, R) for q, z, g in zip(qs, heights, G)]
    efps = [c * fp for c, fp in zip(gamma, fps)]
    single = len(qs) == 1
    if single:
        height, fp, efp = heights[0], fps[0], efps[0]
        dz = qs[0].dz
        ratio = R(2) * qs[0].rhol / (R(3) * qs[0].rhos)
    else:
        # Match convolute: derive spacing from each actual first grid interval.
        step = min(z[1] - z[0] for z in heights)
        height = _height_grid(min(z[0] for z in heights), max(z[-1] for z in heights), step, R)
        fp = _interpolate(heights[0], fps[0], height)
        efp = _interpolate(heights[0], efps[0], height)
        for z, f, e in zip(heights[1:], fps[1:], efps[1:]):
            fp = fp + _interpolate(z, f, height)
            efp = efp + _interpolate(z, e, height)
        dz = height[1] - height[0]
        # Same operation order as run_convolute_gort: average first, then the ratio.
        rhol_ave = rhos_ave = R(0)
        for q in qs:
            rhol_ave = rhol_ave + q.rhol
            rhos_ave = rhos_ave + q.rhos
        rhol_ave, rhos_ave = rhol_ave / R(len(qs)), rhos_ave / R(len(qs))
        ratio = R(2) * rhol_ave / (R(3) * rhos_ave)
    cosine = _libm(math.cos, _radius(qs[0].zenith, R), R)
    pgap = np.column_stack([_transmittance(f, dz, cosine, R) for f in (fp, efp)])
    dpdz = np.empty_like(pgap)
    dpdz[0] = pgap[0]  # A ground probability mass, not a derivative per metre.
    dpdz[-1] = -(pgap[-2] - pgap[-1]) / dz
    dpdz[1:-1] = -(pgap[:-2] - pgap[2:]) / (R(2) * dz)
    wvfm = np.full_like(pgap, np.nan)
    ground = dpdz[0]
    wvfm[0] = ground / ((R(1) - ground) * ratio + ground) / dz
    stop = -1 if single else None
    # The source denominator uses the ground mass dpdz(1,j) for EVERY canopy bin.
    wvfm[1:stop] = dpdz[1:stop] / ((R(1) - ground) + ground / ratio)
    defined = np.ones(len(height), dtype=bool)
    if single:
        defined[-1] = False
    return GortResult(height, G, gamma, fp, efp, pgap, dpdz, wvfm, defined, float(dz), precision)
