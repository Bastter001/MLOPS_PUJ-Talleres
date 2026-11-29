import unittest

import pandas as pd

from src.drift import population_stability_index


class DiscreteDriftTests(unittest.TestCase):

    def test_binary_distribution_shift(self):

        reference = pd.Series(
            [0] * 80 + [1] * 20
        )

        current = pd.Series(
            [0] * 20 + [1] * 80
        )

        psi = population_stability_index(
            reference,
            current
        )

        self.assertGreater(psi, 0.25)

    def test_binary_distribution_stable(self):

        reference = pd.Series(
            [0] * 80 + [1] * 20
        )

        psi = population_stability_index(
            reference,
            reference
        )

        self.assertAlmostEqual(
            psi, 0, places=8
        )

    def test_unseen_discrete_values(self):

        reference = pd.Series(
            [1] * 50 + [2] * 50
        )

        current = pd.Series(
            [3] * 100
        )

        psi = population_stability_index(
            reference,
            current
        )

        self.assertGreater(psi, 0.25)


if __name__ == "__main__":
    unittest.main()
