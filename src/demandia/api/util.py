import json

import pandas as pd


def records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> liste de dictionnaires JSON valides (NaN -> null, dates -> texte)."""
    return json.loads(df.to_json(orient="records", date_format="iso", force_ascii=False))
