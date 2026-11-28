from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


TARGET = "price"

NUMERIC_FEATURES = [
    "bed",
    "bath",
    "acre_lot",
    "house_size"
]

CATEGORICAL_FEATURES = [
    "state",
    "city",
    "zip_code"
]

FEATURES = (
    NUMERIC_FEATURES
    + CATEGORICAL_FEATURES
)

BASELINE_FEATURES = [
    "bed",
    "bath",
    "acre_lot",
    "house_size",
    "state"
]


def build_preprocessor(policy, features=None):

    if features is None:
        features = FEATURES

    config = policy["preprocessing"]

    numeric_columns = [
        name for name in features
        if name in NUMERIC_FEATURES
    ]

    categorical_columns = [
        name for name in features
        if name in CATEGORICAL_FEATURES
    ]

    numeric_pipeline = Pipeline([
        (
            "imputer",
            SimpleImputer(
                strategy="median"
            )
        )
    ])

    categorical_pipeline = Pipeline([
        (
            "imputer",
            SimpleImputer(
                strategy="most_frequent"
            )
        ),
        (
            "encoder",
            OneHotEncoder(
                handle_unknown=config[
                    "unknown_categories"
                ],
                min_frequency=config[
                    "minimum_category_frequency"
                ],
                max_categories=config[
                    "maximum_categories"
                ],
                sparse_output=False
            )
        )
    ])

    return ColumnTransformer([
        (
            "numeric",
            numeric_pipeline,
            numeric_columns
        ),
        (
            "categorical",
            categorical_pipeline,
            categorical_columns
        )
    ], remainder="drop")
