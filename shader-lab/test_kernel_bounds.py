"""Verify a joint magnitude envelope for four radial gradient contributions.

The proof uses rational interval bounds. It assumes finite arithmetic inside
the envelope documented in README.md, not arbitrary shader compiler behavior.
"""

from fractions import Fraction as F
from itertools import product
from math import isqrt
import unittest


def corner_upper(r2):
    # Bound 42 * |gradient| * r * max(0, 0.6 - r^2)^4. Allow padding for
    # gradient length and arithmetic. Round the square root upward.
    scale = 1 << 32
    r = F(isqrt((r2.numerator * scale**2) // r2.denominator) + 1, scale)
    return F(421, 10) * r * max(0, F(60001, 100000) - r2) ** 4


def envelope(point, half, centers):
    # Each corner's displacement is relative to the SAME point. Independent
    # maxima at the four optimal radii are generally not achievable together.
    total = 0
    for center in centers:
        delta = [abs(x - y) for x, y in zip(point, center)]
        pad = half + F(1, 10000)
        low = sum(max(0, v - pad) ** 2 for v in delta)
        high = sum((v + pad) ** 2 for v in delta)
        # For positive support the derivative has the sign of a - 9*r^2.
        total += corner_upper(min(high, max(low, F(60001, 900000))))
    return total


def layouts():
    # All eight possible step results. Sorting axes preserves distances and
    # reduces the cube to two layouts, including the degenerate all-tied case.
    for g in product((0, 1), repeat=3):
        other = [1 - g[i - 1] for i in range(3)]
        axes = sorted((min(a, b), max(a, b)) for a, b in zip(g, other))
        yield (
            (0,) * 3,
            tuple(x - F(1, 6) for x, y in axes),
            tuple(y - F(1, 3) for x, y in axes),
            (F(1, 2),) * 3,
        )


class KernelBounds(unittest.TestCase):
    def test_joint_magnitude(self):
        cases = set(layouts())
        self.assertEqual(len(cases), 2)
        for centers in cases:
            # Outside [-2,2]^3 all four kernels are zero.
            self.assertLessEqual(max(abs(x) for c in centers for x in c), 1)
            stack = [((0, 0, 0), F(2))]
            while stack:
                point, half = stack.pop()
                if envelope(point, half, centers) < F(19, 10):
                    continue
                self.assertGreater(half, F(1, 64), point)
                half /= 2
                for step in product((-half, half), repeat=3):
                    stack.append((tuple(x + y for x, y in zip(point, step)), half))


if __name__ == "__main__":
    unittest.main()
