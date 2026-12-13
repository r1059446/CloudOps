from pathlib import Path
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_PATH = DATA_DIR / "movies.csv"


def load_ratings() -> pd.DataFrame:
    """Laad alle individuele beoordelingen: één rij per (gebruiker, film, score)."""
    return pd.read_csv(DATA_DIR / "ratings.csv", usecols=["userId", "movieId", "rating"])


def load_movies(ratings: pd.DataFrame | None = None) -> pd.DataFrame:
    """Laad films en voeg gemiddelde score en aantal beoordelingen toe.

    `ratings` is optioneel: de evaluatie geeft hier enkel de trainingsratings mee,
    zodat de baseline niet stiekem de testdata gebruikt.
    """
    df = pd.read_csv(DATA_PATH)

    if ratings is None:
        ratings = load_ratings()
    summary = (
        ratings.groupby("movieId")["rating"]
        .agg(rating="mean", votes="count")
        .reset_index()
    )
    df = df.merge(summary, on="movieId", how="left")

    # genres is bv. "Animation|Comedy" -> lijst
    df["genres"] = df["genres"].fillna("").apply(
        lambda g: [x.strip() for x in g.split("|") if x.strip() and x.strip() != "(no genres listed)"]
    )

    # Haal het jaartal uit titels zoals "Toy Story (1995)".
    df["year"] = pd.to_numeric(
        df["title"].str.extract(r"\((\d{4})\)\s*$", expand=False),
        errors="coerce",
    )

    # Films zonder beoordelingen krijgen een neutrale score en nul stemmen.
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce").fillna(0.0)
    df["votes"] = pd.to_numeric(df["votes"], errors="coerce").fillna(0).astype(int)

    return df
