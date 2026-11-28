from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator
)


class PropertyInput(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        allow_inf_nan=False
    )

    bed: float = Field(ge=0)
    bath: float = Field(ge=0)
    acre_lot: float = Field(ge=0)
    house_size: float = Field(gt=0)

    state: str = Field(
        min_length=1,
        max_length=100
    )

    city: str = Field(
        min_length=1,
        max_length=150
    )

    zip_code: str = Field(
        min_length=1,
        max_length=5
    )

    @field_validator("zip_code")
    @classmethod
    def normalize_zip(cls, value):

        if not (
            value.isascii()
            and value.isdigit()
        ):
            raise ValueError(
                "ZIP code must contain only digits"
            )

        return str(int(value))


class PredictionOutput(BaseModel):

    inference_id: str

    prediction: float

    model_name: str

    model_version: str

    mlflow_run_id: str | None

    latency_ms: float

    status: str
