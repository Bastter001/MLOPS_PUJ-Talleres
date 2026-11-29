import unittest

import numpy as np

from sklearn.ensemble import RandomForestRegressor
from sklearn.pipeline import Pipeline

from src.model_manager import ModelManager
from src import settings


class ServingParallelismTests(unittest.TestCase):

    def test_random_forest_parallelism(self):

        model = RandomForestRegressor(n_jobs=2)

        ModelManager.configure_inference(model)

        self.assertEqual(
            model.n_jobs,
            settings.MODEL_INFERENCE_N_JOBS
        )

    def test_pipeline_parallelism(self):

        model = Pipeline([
            (
                "regressor",
                RandomForestRegressor(n_jobs=2)
            )
        ])

        ModelManager.configure_inference(model)

        self.assertEqual(
            model.get_params()["regressor__n_jobs"],
            settings.MODEL_INFERENCE_N_JOBS
        )

    def test_prediction_equivalence(self):

        X = np.arange(80).reshape(40, 2)
        y = np.arange(40, dtype=float) + 100

        model = RandomForestRegressor(
            n_estimators=10,
            random_state=42,
            n_jobs=2
        )

        model.fit(X, y)

        before = model.predict(X)

        ModelManager.configure_inference(model)

        after = model.predict(X)

        np.testing.assert_allclose(
            before,
            after,
            rtol=1e-10,
            atol=1e-10
        )


if __name__ == "__main__":
    unittest.main()
