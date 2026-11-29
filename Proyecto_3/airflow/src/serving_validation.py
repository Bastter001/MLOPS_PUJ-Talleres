import numpy as np
import pandas as pd

import mlflow.sklearn


def validate_registered_model(
    model_name,
    version,
    loader=None
):

    if loader is None:
        loader = mlflow.sklearn.load_model

    uri = f"models:/{model_name}/{version}"

    model = loader(uri)

    sample = {
        "bed": 3.0,
        "bath": 2.0,
        "acre_lot": 0.23,
        "house_size": 1837.0,
        "state": "Texas",
        "city": "Houston",
        "zip_code": "77001"
    }

    unknown = {
        **sample,
        "state": "UnknownState",
        "city": "UnknownCity",
        "zip_code": "99999"
    }

    frame = pd.DataFrame([
        sample,
        unknown
    ])

    predictions = np.asarray(
        model.predict(frame),
        dtype=float
    )

    if predictions.shape != (2,):

        raise RuntimeError(
            "Unexpected registered model output shape"
        )

    if not np.isfinite(predictions).all():

        raise RuntimeError(
            "Non-finite registered model predictions"
        )

    if (predictions <= 0).any():

        raise RuntimeError(
            "Non-positive registered model predictions"
        )

    return {
        "model_uri": uri,
        "version": str(version),
        "predictions": predictions.tolist(),
        "unknown_categories_supported": True,
        "status": "PASS"
    }
