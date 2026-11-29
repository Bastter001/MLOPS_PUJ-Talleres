NUMERIC_FIELDS = {
    "price",
    "bed",
    "bath",
    "acre_lot",
    "house_size"
}

IDENTIFIER_FIELDS = {
    "brokered_by",
    "street",
    "zip_code"
}

TEXT_FIELDS = {
    "status",
    "city",
    "state",
    "prev_sold_date"
}


def inspect_observed_types(observed_types):

    scalar_numeric = {
        "int",
        "float",
        "str",
        "NoneType"
    }

    scalar_text = {
        "str",
        "NoneType"
    }

    incompatible = {}

    for column, observed in observed_types.items():

        if column in NUMERIC_FIELDS:
            allowed = scalar_numeric

        elif column in IDENTIFIER_FIELDS:
            allowed = scalar_numeric

        elif column in TEXT_FIELDS:
            allowed = scalar_text

        else:
            continue

        invalid = set(observed) - allowed

        if invalid:

            incompatible[column] = sorted(
                invalid
            )

    return {
        "compatible": not incompatible,
        "incompatible_types": incompatible
    }
