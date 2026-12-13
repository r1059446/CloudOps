"""Regelgebaseerde AI-agent die aanbevelingen verfijnt op basis van gebruikersinput.

De agent doorloopt bij elk bericht dezelfde cyclus:
1. Waarnemen: het bericht, het profiel (duimpjes) en de wensen uit vorige
   berichten (de browser stuurt die telkens mee; de server bewaart niets).
2. Interpreteren (`interpret`): vaste regels met trefwoorden en reguliere
   expressies, in het Nederlands en Engels, halen wensen uit de tekst: genres,
   periode, minimale score, bekendheid, een referentiefilm ("like The Matrix")
   of "reset". Een ontkenning ("geen", "no", "minder", ...) keert de woorden
   die erna komen om; "horror is niet mijn ding" wordt eerst "geen horror".
3. Handelen (`RefinementAgent.respond`): de gepersonaliseerde recommender maakt
   een ranglijst en de agent filtert die op de wensen. Te weinig resultaten?
   Dan vult hij aan met populaire films die wel passen, en daarna met films
   die enkel de zachte wensen (score, bekendheid) missen.
4. Uitleggen: het antwoord zegt wat de agent begreep en wat hij deed.

Er is bewust geen taalmodel (LLM): geen API-sleutel, geen kosten per vraag, en
elk antwoord is terug te voeren op een regel in deze file.
"""

import re
from dataclasses import dataclass

import pandas as pd

from app.personalized import ItemBasedRecommender
from app.recommender import BaselineRecommender
from app.schemas import Preferences

POPULAR_VOTES = 50   # vanaf zoveel ratings noemen we een film "bekend"
RECENT_YEAR = 2010   # "recent" = vanaf dit jaar
CLASSIC_YEAR = 1979  # "oud/klassiek" = tot en met dit jaar
HIGH_RATING = 4.0    # "goed beoordeeld" = gemiddeld minstens dit

# ---------- Woordenlijsten ----------
GENRE_WORDS = {
    "Action": "action actie actiefilm actiefilms",
    "Adventure": "adventure adventures avontuur avontuurlijk avontuurlijke",
    "Animation": "animation animated animatie animatiefilm tekenfilm tekenfilms cartoon cartoons",
    "Children": "children kids kid family familie familiefilm kinderen kinderfilm kinderfilms gezin",
    "Comedy": "comedy comedies komedie komedies funny grappig grappige grappigs grappiger grappigers "
              "lachen humor hilarious feelgood vrolijk vrolijke luchtig luchtige",
    "Crime": "crime misdaad gangster gangsters mafia maffia heist",
    "Documentary": "documentary documentaries documentaire documentaires docu docus",
    "Drama": "drama dramas emotional emotioneel emotionele sad verdrietig tearjerker",
    "Fantasy": "fantasy magic magie magisch wizard wizards tovenaar",
    "Film-Noir": "noir",
    "Horror": "horror horrorfilm horrorfilms scary eng enge griezel griezelfilm griezelig",
    "Musical": "musical musicals",
    "Mystery": "mystery mysterie mysterieus mysterieuze whodunit",
    "Romance": "romance romantic romantisch romantische romantiek liefde",
    "Sci-Fi": "scifi space ruimte futuristic futuristisch futuristische aliens",
    "Thriller": "thriller thrillers spannend spannende suspense",
    "War": "war oorlog oorlogsfilm oorlogsfilms",
    "Western": "western westerns cowboy cowboys",
}
WORD_TO_GENRES = {word: [genre] for genre, words in GENRE_WORDS.items() for word in words.split()}
WORD_TO_GENRES["romcom"] = ["Romance", "Comedy"]
for _word in "violence violent geweld gewelddadig gewelddadige bloody bloederig".split():
    WORD_TO_GENRES[_word] = ["Action", "Crime", "War", "Horror"]

NEGATIONS = set("no not without less fewer nothing never hate dislike avoid skip except "
                "geen niet zonder minder nooit haat hekel vermijd behalve".split())
NEW_WORDS = set("new newer recent modern latest nieuw nieuwe nieuwer nieuwere recenter recente moderne".split())
OLD_WORDS = set("old older classic classics retro oud oude ouder oudere klassiek klassieke klassieker klassiekers".split())
QUALITY_WORDS = set("toprated best beste acclaimed masterpiece masterpieces meesterwerk meesterwerken".split())
POPULAR_WORDS = set("popular populair populaire famous wellknown bekend bekende mainstream blockbuster blockbusters".split())
HIDDEN_WORDS = set("hiddengem obscure lesserknown onbekend onbekende underrated ondergewaardeerd "
                   "ondergewaardeerde verborgen indie".split())
RESET_WORDS = {"reset", "opnieuw", "herstart", "startover"}
DECADE_WORDS = {
    "twenties": 1920, "thirties": 1930, "forties": 1940, "fifties": 1950, "sixties": 1960,
    "seventies": 1970, "eighties": 1980, "nineties": 1990,
}
DUTCH_DECADES = {
    "twintig": 1920, "dertig": 1930, "veertig": 1940, "vijftig": 1950, "zestig": 1960,
    "zeventig": 1970, "tachtig": 1980, "negentig": 1990,
}

# Woordgroepen die we eerst tot één woord herleiden, zodat de regels eenvoudig blijven.
PHRASES = [
    (r"n't\b", " not"),
    (r"\bscience[ -]?fiction\b|\bsci[ -]?fi\b", "scifi"),
    (r"\bfilm[ -]noir\b", "noir"),
    (r"\bfeel[ -]good\b", "feelgood"),
    (r"\brom[ -]com\b", "romcom"),
    (r"\b(?:top|highly|well|best)[ -]rated\b|\bhigh(?:ly)? (?:rating|score)s?\b|\bgood reviews\b", "toprated"),
    (r"\b(?:goed|hoog) beoordeelde?\b|\bhoge (?:score|rating|waardering)\b|\bgoede (?:reviews|recensies)\b", "toprated"),
    (r"\bhidden gems?\b|\bverborgen parels?\b", "hiddengem"),
    (r"\b(?:lesser|less)[ -]known\b|\bminder bekende?\b", "lesserknown"),
    (r"\bwell[ -]known\b", "wellknown"),
    (r"\bstart (?:over|again)\b|\bbegin opnieuw\b", "startover"),
    (r"\b(?:any|all|every) genres?\b|\balle genres\b|\belk genre\b", "anygenre"),
    (r"\banything but\b", "except"),  # anders splitst "but" de zin in twee wensen
]

# "horror is niet mijn ding", "horror vind ik niet leuk": hier staat de ontkenning ná wat
# je niet wil. Zo'n deelzin herschrijven we eerst tot "geen horror".
DISLIKED = re.compile(
    r"^(?P<what>.+?)\s+(?:"
    r"(?:is|zijn|are)\s+(?:niet|not|niks|nothing)\s+(?:echt\s+|really\s+)?"
    r"(?:mijn ding|my thing|voor mij|for me|mijn smaak|my taste)"
    r"|vind ik\s+(?:niet leuk|niks|stom|saai)"
    r")\b"
)

# "movies like X", "zoals X", ... : X is mogelijk een filmtitel.
REFERENCE = re.compile(
    r"(?:^|\b(?:movies?|films?|something|anything|stuff|more|meer|iets)\s+)like\s+(?P<a>[^,.;!?]+)"
    r"|\b(?:similar to|zoals|net als|lijkt op|vergelijkbaar met|iets als|films? als|meer als)\s+(?P<b>[^,.;!?]+)",
    re.IGNORECASE,
)
# Deelzinnen: splits op leestekens (gevolgd door een spatie, zodat "3.5" heel blijft)
# en op voegwoorden, zodat "geen horror maar wel komedie" twee wensen worden.
CLAUSES = re.compile(r"[,.;!?]+(?=\s|$)|\n+|\b(?:and|but|en|maar|though|however)\b")
YEAR_RANGE = re.compile(
    r"\b(?:(?:between|tussen|from|van)\s+)?((?:19|20)\d{2})\s*(?:-|–|and|en|to|tot)\s*((?:19|20)\d{2})\b"
)
YEAR_FROM = re.compile(r"\b(?:after|since|from|na|vanaf|sinds|newer than|nieuwer dan)\s+((?:19|20)\d{2})\b")
YEAR_BEFORE = re.compile(r"\b(?:before|voor|older than|ouder dan)\s+((?:19|20)\d{2})\b")
YEAR_UNTIL = re.compile(r"\b(?:until|till|up to|tot|tot en met)\s+((?:19|20)\d{2})\b")
STARS = re.compile(r"\b([1-5](?:[.,]5)?)\s*(?:\+|stars?\b|sterren\b|ster\b)")
DECADE_PATTERNS = [
    (re.compile(r"\b(19[0-9]|20[0-2])0'?s\b"), lambda d: int(d) * 10),                  # 1990s, 2000s
    (re.compile(r"(?<!\d)'?([0-9])0'?s\b"), lambda d: (2000 if int(d) < 2 else 1900) + int(d) * 10),  # 90s
    (re.compile(r"\bjaren\s+'?(19[0-9]0|20[0-2]0)\b"), int),                              # jaren 2000
    (re.compile(r"\bjaren\s+'?([0-9]0)\b"), lambda d: (2000 if int(d) < 20 else 1900) + int(d)),  # jaren 90
    (re.compile(r"\bjaren\s+(" + "|".join(DUTCH_DECADES) + r")\b"), DUTCH_DECADES.get),    # jaren negentig
]


# ---------- Titels herkennen ----------
def normalize_title(title: str) -> str:
    """'Matrix, The (1999)' -> 'the matrix'; 'Monsters, Inc.' -> 'monsters inc'."""
    title = re.sub(r"\([^)]*\)", "", title).strip()
    article = re.match(r"^(.*), (The|A|An)$", title)
    if article:
        title = f"{article.group(2)} {article.group(1)}"
    return " ".join(re.sub(r"[^\w\s]", " ", title.lower()).split())


class TitleIndex:
    """Zoekt een film op titel; bij gelijke titels wint de film met de meeste ratings."""

    def __init__(self, movies: pd.DataFrame):
        ordered = movies.sort_values("votes", ascending=False)
        self._titles = [(normalize_title(t), int(m)) for t, m in zip(ordered["title"], ordered["movieId"])]

    def find(self, text: str) -> tuple[int, int] | None:
        """Probeer steeds kortere stukken van `text` als titel.

        Geeft (movieId, aantal gebruikte woorden) terug, of None.
        Eén woord moet exact een titel zijn ('alien'); bij meer woorden mag het
        ook het begin van een titel zijn ('star wars' -> Star Wars: Episode IV).
        """
        words = normalize_title(text).split()
        for size in range(min(len(words), 8), 0, -1):
            candidate = " ".join(words[:size])
            for title, movie_id in self._titles:
                if title == candidate:
                    return movie_id, size
            if size > 1:
                for title, movie_id in self._titles:
                    if title.startswith(candidate + " "):
                        return movie_id, size
        return None


# ---------- Stap 2: interpreteren ----------
@dataclass
class Interpretation:
    preferences: Preferences
    understood: list[str]
    unknown_reference: str | None = None


def interpret(message: str, current: Preferences, titles: TitleIndex, title_of: dict[int, str]) -> Interpretation:
    """Zet een bericht om in bijgewerkte wensen + een lijst van wat begrepen werd."""
    prefs = current.model_copy(deep=True)
    understood: list[str] = []

    lowered = message.strip().lower()
    for pattern, replacement in PHRASES:
        lowered = re.sub(pattern, replacement, lowered)

    # Reset eerst, zodat "reset, only comedy" daarna nog een nieuwe wens kan zetten.
    if RESET_WORDS & set(re.findall(r"\w+", lowered)):
        prefs = Preferences()
        understood.append("cleared all earlier wishes")

    # Referentiefilm ("more like The Matrix"): zoek de langste titel die past.
    unknown_reference = None
    if match := REFERENCE.search(message):
        phrase = match.group("a") or match.group("b")
        if found := titles.find(phrase):
            movie_id, size = found
            if movie_id not in prefs.reference_movies:
                prefs.reference_movies = [*prefs.reference_movies, movie_id][-10:]
            understood.append(f"using {title_of.get(movie_id, 'that movie')} as a reference")
            # Haal de titel uit de tekst, zodat bv. "Scary Movie" geen genrewens wordt.
            title_words = normalize_title(phrase).split()[:size]
            lowered = re.sub(r"\W+".join(map(re.escape, title_words)), " ", lowered, count=1)
        else:
            unknown_reference = phrase.strip()

    # Periodes met twee jaartallen ("between 1990 and 2000") vóór we op "and" splitsen.
    for start, end in YEAR_RANGE.findall(lowered):
        prefs.year_min, prefs.year_max = sorted((int(start), int(end)))
        understood.append(f"movies from {prefs.year_min}–{prefs.year_max}")
    lowered = YEAR_RANGE.sub(" ", lowered)

    for clause in CLAUSES.split(lowered):
        clause = DISLIKED.sub(r"geen \g<what>", clause.strip())
        positive, negative = split_on_negation(clause)
        _genres(positive, negative, prefs, understood)
        _years(clause, positive, negative, prefs, understood)
        _quality_and_popularity(clause, positive, negative, prefs, understood)

    return Interpretation(prefs, understood, unknown_reference)


def split_on_negation(clause: str) -> tuple[set[str], set[str]]:
    """Woorden vóór een ontkenning zijn gewone wensen, woorden erna worden omgekeerd.

    'iets grappigs zonder horror' -> ({'iets', 'grappigs'}, {'horror'})
    """
    positive, negative, negated = set(), set(), False
    for word in re.findall(r"\w+", clause):
        if word in NEGATIONS:
            negated = True
        else:
            (negative if negated else positive).add(word)
    return positive, negative


def _genres_in(words: set[str]) -> list[str]:
    found = []
    for word in sorted(words):
        found += [g for g in WORD_TO_GENRES.get(word, []) if g not in found]
    return found


def _genres(positive: set[str], negative: set[str], prefs: Preferences, understood: list[str]) -> None:
    if "anygenre" in positive:
        prefs.include_genres, prefs.exclude_genres = [], []
        understood.append("any genre again")
    wanted, unwanted = _genres_in(positive), _genres_in(negative)
    for genre in wanted:
        prefs.exclude_genres = [g for g in prefs.exclude_genres if g != genre]
        if genre not in prefs.include_genres:
            prefs.include_genres = [*prefs.include_genres, genre]
    for genre in unwanted:
        prefs.include_genres = [g for g in prefs.include_genres if g != genre]
        if genre not in prefs.exclude_genres:
            prefs.exclude_genres = [*prefs.exclude_genres, genre]
    if wanted:
        understood.append("focus on " + " / ".join(wanted))
    if unwanted:
        understood.append("no " + " / ".join(unwanted))


def _decade(clause: str, positive: set[str]) -> int | None:
    """Vind een decennium ('90s', 'jaren 90', 'nineties'), tenzij het ontkend wordt."""
    for pattern, to_year in DECADE_PATTERNS:
        if match := pattern.search(clause):
            words_before = set(re.findall(r"\w+", clause[:match.start()]))
            return None if words_before & NEGATIONS else to_year(match.group(1))
    return next((year for word, year in DECADE_WORDS.items() if word in positive), None)


def _years(clause: str, positive: set[str], negative: set[str], prefs: Preferences, understood: list[str]) -> None:
    explicit = False
    if decade := _decade(clause, positive):
        prefs.year_min, prefs.year_max = decade, decade + 9
        understood.append(f"movies from the {decade}s")
        explicit = True
    if match := YEAR_FROM.search(clause):
        prefs.year_min = int(match.group(1))
        understood.append(f"from {prefs.year_min} onwards")
        explicit = True
    if match := YEAR_BEFORE.search(clause):
        prefs.year_max = int(match.group(1)) - 1
        understood.append(f"up to {prefs.year_max}")
        explicit = True
    elif match := YEAR_UNTIL.search(clause):
        prefs.year_max = int(match.group(1))
        understood.append(f"up to {prefs.year_max}")
        explicit = True
    if explicit:
        return  # een jaartal is preciezer dan "nieuwer" of "klassiek" in dezelfde deelzin ("newer than 2000")
    if positive & NEW_WORDS:
        prefs.year_min, prefs.year_max = RECENT_YEAR, None
        understood.append(f"recent movies (from {RECENT_YEAR})")
    if negative & NEW_WORDS:
        prefs.year_max = RECENT_YEAR - 1
        understood.append(f"nothing newer than {prefs.year_max}")
    if positive & OLD_WORDS:
        prefs.year_min, prefs.year_max = None, CLASSIC_YEAR
        understood.append(f"classics (up to {CLASSIC_YEAR})")
    if negative & OLD_WORDS:
        prefs.year_min = CLASSIC_YEAR + 1
        understood.append(f"nothing older than {prefs.year_min}")


def _quality_and_popularity(clause: str, positive: set[str], negative: set[str], prefs: Preferences,
                            understood: list[str]) -> None:
    if match := STARS.search(clause):
        prefs.min_rating = float(match.group(1).replace(",", "."))
        understood.append(f"rating {prefs.min_rating:.1f} or higher")
    elif positive & QUALITY_WORDS:
        prefs.min_rating = HIGH_RATING
        understood.append(f"rating {HIGH_RATING:.1f} or higher")
    elif negative & QUALITY_WORDS:
        prefs.min_rating = None
        understood.append("any rating")

    if positive & HIDDEN_WORDS or negative & POPULAR_WORDS:
        prefs.popularity = "hidden"
        understood.append("lesser-known titles")
    elif positive & POPULAR_WORDS or negative & HIDDEN_WORDS:
        prefs.popularity = "popular"
        understood.append("well-known titles")


def describe(prefs: Preferences, title_of: dict[int, str]) -> list[str]:
    """De actieve wensen als korte labels voor de interface."""
    labels = []
    if prefs.include_genres:
        labels.append("Genre: " + " / ".join(prefs.include_genres))
    if prefs.exclude_genres:
        labels.append("No " + " / ".join(prefs.exclude_genres))
    if prefs.year_min and prefs.year_max:
        labels.append(f"{prefs.year_min}–{prefs.year_max}")
    elif prefs.year_min:
        labels.append(f"From {prefs.year_min}")
    elif prefs.year_max:
        labels.append(f"Up to {prefs.year_max}")
    if prefs.min_rating:
        labels.append(f"Rating ≥ {prefs.min_rating:.1f}")
    if prefs.popularity:
        labels.append("Lesser-known" if prefs.popularity == "hidden" else "Well-known")
    labels += [f"Like {title_of.get(m, m)}" for m in prefs.reference_movies]
    return labels


def apply_filters(movies: pd.DataFrame, prefs: Preferences) -> pd.DataFrame:
    """Hou enkel de films over die aan alle wensen voldoen."""
    keep = pd.Series(True, index=movies.index)
    if prefs.include_genres:
        keep &= movies["genres"].apply(lambda gs: any(g in gs for g in prefs.include_genres))
    if prefs.exclude_genres:
        keep &= ~movies["genres"].apply(lambda gs: any(g in gs for g in prefs.exclude_genres))
    if prefs.year_min:
        keep &= movies["year"] >= prefs.year_min
    if prefs.year_max:
        keep &= movies["year"] <= prefs.year_max
    if prefs.min_rating:
        keep &= movies["rating"] >= prefs.min_rating
    if prefs.popularity == "popular":
        keep &= movies["votes"] >= POPULAR_VOTES
    elif prefs.popularity == "hidden":
        keep &= movies["votes"] < POPULAR_VOTES
    return movies[keep]


# ---------- Stap 3 en 4: handelen en uitleggen ----------
@dataclass
class AgentAnswer:
    reply: str
    understood: list[str]
    active_filters: list[str]
    preferences: Preferences
    strategy: str
    results: pd.DataFrame


class RefinementAgent:

    def __init__(self, personal: ItemBasedRecommender, baseline: BaselineRecommender):
        self.personal = personal
        movies = baseline.movies
        self.titles = TitleIndex(movies)
        self.title_of = dict(zip(movies["movieId"].astype(int), movies["title"]))
        # Reservelijst: de baseline-ranglijst, voor wie nog geen profiel heeft of om aan te vullen.
        self.popular = baseline.popular(limit=len(movies), min_votes=20).assign(
            score=float("nan"), because=-1, reason="Popular pick"
        )

    def respond(self, message: str, liked: list[int], disliked: list[int],
                preferences: Preferences, limit: int = 8) -> AgentAnswer:
        # Stap 2: interpreteren.
        found = interpret(message, preferences, self.titles, self.title_of)
        prefs = found.preferences

        # Stap 3: handelen. Persoonlijke ranglijst (profiel + referentiefilms) ...
        seeds = list(dict.fromkeys([*liked, *prefs.reference_movies]))
        ranked = self.personal.score_all(self.personal.profile_weights(seeds, disliked))
        personal = ranked[ranked["score"] > 0]
        strategy = "personalized" if not personal.empty else "popular"

        # ... dan filteren op de wensen, en zo nodig aanvullen.
        excluded = {*seeds, *disliked}
        candidates = [personal, self.popular]
        picks = self._first_matches(candidates, prefs, excluded, limit)
        personal_count = int(picks["score"].notna().sum())
        relaxed = False
        if len(picks) < limit and (prefs.min_rating or prefs.popularity):
            softer = prefs.model_copy(update={"min_rating": None, "popularity": None})
            extra = self._first_matches(candidates, softer, excluded | set(picks["movieId"]), limit - len(picks))
            relaxed = not extra.empty
            if relaxed:
                picks = pd.concat([picks, extra], ignore_index=True) if not picks.empty else extra

        # Stap 4: uitleggen.
        notes = []
        if found.unknown_reference:
            notes.append(f"I couldn't find a movie called “{found.unknown_reference}”.")
        if strategy == "personalized" and 0 < len(picks) and personal_count < len(picks) and not relaxed:
            notes.append(f"Only {personal_count} personal matches fit every wish, so I added popular movies that do.")
        if relaxed:
            notes.append("There weren't enough matches, so the last movies ignore the rating/popularity wish.")
        reply = self._reply(found.understood, strategy, len(seeds), picks, notes)

        return AgentAnswer(
            reply=reply,
            understood=found.understood,
            active_filters=describe(prefs, self.title_of),
            preferences=prefs,
            strategy=f"agent:{strategy}",
            results=picks,
        )

    @staticmethod
    def _first_matches(candidates: list[pd.DataFrame], prefs: Preferences, excluded: set[int],
                       limit: int) -> pd.DataFrame:
        """De eerste `limit` films die aan de wensen voldoen, in volgorde van de kandidatenlijsten."""
        matching = [apply_filters(c, prefs) for c in candidates]
        matching = [m for m in matching if not m.empty]
        if not matching:
            return candidates[-1].iloc[0:0]
        fits = pd.concat(matching, ignore_index=True)
        fits = fits[~fits["movieId"].isin(excluded)].drop_duplicates("movieId")
        return fits.head(limit).reset_index(drop=True)

    @staticmethod
    def _reply(understood: list[str], strategy: str, profile_size: int, picks: pd.DataFrame,
               notes: list[str]) -> str:
        if understood:
            parts = ["Got it: " + "; ".join(understood) + "."]
        else:
            parts = ["I couldn't find a clear wish in that. Try “no horror, something from the 90s”, "
                     "“more like The Matrix” or “hidden gems with a high rating”."]
        if strategy == "personalized":
            parts.append(f"Ranked for your taste profile ({profile_size} movie{'s' * (profile_size != 1)}).")
        else:
            parts.append("Your profile is still empty, so I started from the popular list — "
                         "like a few movies for personal picks.")
        parts += notes
        if picks.empty:
            parts.append("No movies match all of these wishes. Remove one, or type “reset”.")
        return " ".join(parts)
