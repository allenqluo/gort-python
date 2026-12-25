"""Optional analysis aid: emulate the maths library of the Windows gfortran (MinGW) runtime.

Not part of the solver package. The package evaluates exp/cos/tan correctly rounded,
which is deterministic on every platform. The gfortran 13.2 / MinGW build used for the
references was found to take tan() from msvcrt.dll, which is occasionally 1 ulp from
the correctly rounded value; exp and cos behaved as correctly rounded. Emulating that
tan() demonstrates that the residual real8 differences come from libm, not from GORT.

    with gfortran_mingw_libm():
        result = run_gort(inputs)          # precision="double" only is affected
"""

from contextlib import contextmanager
import ctypes
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "gort-core/src"))
import gort.solver as solver  # noqa: E402


def available():
    if sys.platform != "win32":
        return False
    try:
        ctypes.CDLL("msvcrt").tan
        return True
    except (OSError, AttributeError):
        return False


# ---------------------------------------------------------------------------
# glibc >= 2.27 expf (sysdeps/ieee754/flt-32/e_expf.c, e_exp2f_data.c), used by the
# historical Linux executable (ELF x86-64, GCC 8.5.0, expf@GLIBC_2.27). On CPUs with
# FMA, glibc's x86-64 ifunc selects a build compiled with -mfma, in which GCC
# contracts the three a*b+c steps into fused multiply-adds.
_EXP2F_TAB = (
    0x3ff0000000000000, 0x3fefd9b0d3158574, 0x3fefb5586cf9890f, 0x3fef9301d0125b51,
    0x3fef72b83c7d517b, 0x3fef54873168b9aa, 0x3fef387a6e756238, 0x3fef1e9df51fdee1,
    0x3fef06fe0a31b715, 0x3feef1a7373aa9cb, 0x3feedea64c123422, 0x3feece086061892d,
    0x3feebfdad5362a27, 0x3feeb42b569d4f82, 0x3feeab07dd485429, 0x3feea47eb03a5585,
    0x3feea09e667f3bcd, 0x3fee9f75e8ec5f74, 0x3feea11473eb0187, 0x3feea589994cce13,
    0x3feeace5422aa0db, 0x3feeb737b0cdc5e5, 0x3feec49182a3f090, 0x3feed503b23e255d,
    0x3feee89f995ad3ad, 0x3feeff76f2fb5e47, 0x3fef199bdd85529c, 0x3fef3720dcef9069,
    0x3fef5818dcfba487, 0x3fef7c97337b9b5f, 0x3fefa4afa2a490da, 0x3fefd0765b6e4540)
_N = 32
_SHIFT = float.fromhex("0x1.8p+52")
_INVLN2N = float.fromhex("0x1.71547652b82fep+0") * _N
_C = (float.fromhex("0x1.c6af84b912394p-5") / _N / _N / _N,
      float.fromhex("0x1.ebfce50fac4f3p-3") / _N / _N,
      float.fromhex("0x1.62e42ff0c52d6p-1") / _N)


def _fma(a, b, c):
    """Exactly rounded a*b+c (math.fma needs Python 3.13)."""
    from fractions import Fraction
    return float(Fraction(a) * Fraction(b) + Fraction(c))


def glibc_expf(x, fma=True):
    """Bit-faithful model of glibc expf for |x| < 88 (float32 in, float32 out)."""
    import struct
    xd = float(np.float32(x))
    if abs(xd) >= 88.0:
        return np.float32(math.exp(xd))  # outside the GORT range; not modelled
    z = _INVLN2N * xd
    kd = z + _SHIFT
    ki = struct.unpack("<Q", struct.pack("<d", kd))[0]
    kd -= _SHIFT
    r = z - kd
    t = (_EXP2F_TAB[ki % _N] + (ki << (52 - 5))) & 0xFFFFFFFFFFFFFFFF
    s = struct.unpack("<d", struct.pack("<Q", t))[0]
    if fma:
        zz = _fma(_C[0], r, _C[1])
        y = _fma(_C[2], r, 1.0)
        y = _fma(zz, r * r, y)
    else:
        zz = _C[0] * r + _C[1]
        y = _C[2] * r + 1.0
        y = zz * (r * r) + y
    return np.float32(y * s)


@contextmanager
def linux_glibc_libm(fma=True):
    """Temporarily route float32 exp() through the glibc expf model."""
    original = solver._libm

    def patched(func, x, R):
        if func is math.exp and R is np.float32:
            return glibc_expf(x, fma)
        return original(func, x, R)

    solver._libm = patched
    try:
        yield
    finally:
        solver._libm = original


@contextmanager
def gfortran_mingw_libm():
    """Temporarily route float64 tan() through msvcrt.dll (Windows only)."""
    if not available():
        raise RuntimeError("msvcrt.dll emulation is only available on Windows")
    tan = ctypes.CDLL("msvcrt").tan
    tan.restype, tan.argtypes = ctypes.c_double, [ctypes.c_double]
    original = solver._libm

    def patched(func, x, R):
        if func is math.tan and R is np.float64:
            return R(tan(float(x)))
        return original(func, x, R)

    solver._libm = patched
    try:
        yield
    finally:
        solver._libm = original
