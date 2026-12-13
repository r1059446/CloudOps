# Milestone 4 — Personalisatie & AI-agent

Dit document legt uit hoe CineMatch persoonlijke aanbevelingen maakt, hoe de agent ze verfijnt, en hoe we aantonen dat dit beter werkt dan de baseline.

| Criterium milestone 4 | Waar zie je het? |
| --- | --- |
| Aanbevelingen zijn aantoonbaar gepersonaliseerd | `POST /recommendations/personalized`, `GET /users/{id}/recommendations`, sectie *Your taste profile* in de webinterface, tests in `tests/test_api.py` |
| Agent verfijnt aanbevelingen op basis van input | `POST /agent/refine`, paneel *Ask CineMatch* in de webinterface, tests in `tests/test_agent.py` |
| Verschil baseline vs. gepersonaliseerd | knop *Compare with baseline*, `POST /recommendations/compare`, offline evaluatie hieronder (`python -m app.evaluation`), dashboard op `/dashboard` |
| Portfolio grotendeels bijgewerkt | [`portfolio.md`](portfolio.md) |
| Optioneel: dashboard | `/dashboard` (link rechtsboven in de app), `GET /stats`, zie [sectie 4](#4-dashboard-optioneel) |

## Waar wordt welke data verwerkt?

```text
data/ratings.csv (100.836 ratings van 610 gebruikers)
        │
        ├─► data_loader.load_movies()      → gemiddelde score + aantal ratings per film (baseline)
        │
        └─► personalized.ItemBasedRecommender
               1x bij het opstarten: film × film-gelijkenismatrix (2.269 × 2.269, ±20 MB)
               per aanvraag: profiel × gelijkenissen → score per film
                        │
                        └─► agent.RefinementAgent: filtert en verklaart op basis van tekst
```

- Alle data zit in de container image (`data/*.csv`); er is geen database.
- Het profiel van een bezoeker (duimpjes) staat **in de browser** (`localStorage`) en wordt bij elke aanvraag meegestuurd. De server bewaart niets per bezoeker. Dat past bij Azure Container Apps met 0–1 replica's: na het afschalen gaat er geen gebruikersdata verloren, want die stond nooit op de server.
- De wensen die de agent onthoudt (`preferences`) gaan op dezelfde manier heen en terug.

## 1. Personalisatie: item-based collaborative filtering

Code: [`film-recommender/app/personalized.py`](../film-recommender/app/personalized.py)

**Idee:** twee films lijken op elkaar als *dezelfde mensen* ze beoordelen en goed vinden. Wie *Toy Story* goed vond, vond vaak ook *Monsters, Inc.* goed. We kijken dus niet naar de inhoud van de film (genre, acteurs), maar naar het gedrag van andere kijkers.

**Training (één keer, ±0,2 s):**

1. Enkel films met minstens 10 ratings komen in het model (2.269 films). Met minder ratings is een gelijkenis te toevallig.
2. Matrix met één rij per gebruiker en één kolom per film; in elke cel de rating, 0 als de gebruiker de film niet zag.
3. Cosine similarity tussen elk paar filmkolommen: 1 = exact hetzelfde patroon, 0 = niemand beoordeelde beide films.

**Aanbevelen (per aanvraag, enkele milliseconden):**

- Een profiel is een gewicht per film: 👍 = +1, 👎 = −1. Voor een bestaande MovieLens-gebruiker tellen enkel de films die hij **beter dan zijn eigen gemiddelde** vond, met als gewicht hoeveel beter.
- `score(film) = Σ gewicht(profielfilm) × gelijkenis(profielfilm, film)`
- Films die je al beoordeelde komen niet terug. We tonen de hoogste positieve scores.
- Bij elke aanbeveling tonen we de profielfilm die het meest bijdroeg: *"Because you liked Alien (1979)"*.
- **Cold start:** zit geen enkele profielfilm in het model (leeg profiel of enkel zeldzame films), dan valt de API terug op de baseline (`strategy: "popular:cold-start"`).

### Waarom deze variant?

We hebben drie gelijkenismaten en drie manieren van wegen offline vergeleken (zelfde opzet als de evaluatie hieronder):

| Gelijkenis | Gewichten | precision@10 |
| --- | --- | ---: |
| adjusted cosine (rating min gebruikersgemiddelde) | alle ratings, gecentreerd | 0,090 |
| adjusted cosine | enkel boven gemiddelde | 0,100 |
| binair (wel/niet gezien) | enkel boven gemiddelde | 0,166 |
| **gewone cosine op ratings** | **enkel boven gemiddelde** | **0,180** |

Adjusted cosine is het klassieke leerboekvoorbeeld, maar is gemaakt om een *rating te voorspellen*. Wij moeten een *top-10 rangschikken*, en dan is "werd door dezelfde mensen gezien én goed gevonden" een sterker signaal. Films onder je eigen gemiddelde meetellen als negatief signaal maakte het slechter: ook een film die je matig vond, zegt iets over wat je kijkt. Een expliciet 👎 in de interface is wel een duidelijk "toon me dit niet", daarom telt dat als −1.

Ook de drempel voor het aantal ratings werd getest: 5, 10 en 20 ratings gaven bijna dezelfde precision (0,179–0,183); 10 is een goed evenwicht tussen kwaliteit en het aantal films dat kan worden aanbevolen.

## 2. De AI-agent: regelgebaseerd verfijnen

Code: [`film-recommender/app/agent.py`](../film-recommender/app/agent.py)

De agent neemt bij elk bericht dezelfde stappen:

1. **Waarnemen** — bericht + profiel + wensen uit vorige berichten.
2. **Interpreteren** — vaste regels (trefwoorden en reguliere expressies, Nederlands en Engels) zetten tekst om in wensen.
3. **Handelen** — de persoonlijke ranglijst filteren op de wensen; te weinig resultaten → aanvullen.
4. **Uitleggen** — antwoorden wat hij begreep en wat hij deed.

| Soort wens | Voorbeelden | Effect |
| --- | --- | --- |
| Genre | "comedy", "iets grappigs", "spannend", "kids", "romcom" | film moet minstens één van de gevraagde genres hebben |
| Ontkenning | "no horror", "geen drama", "zonder romantiek", "less violent", "ik heb een hekel aan horror", "anything but horror" | genres **na** het ontkenningswoord worden uitgesloten |
| Afkeer achteraan | "horror is niet mijn ding", "horror vind ik niet leuk", "horror isn't for me" | eerst herschreven tot "geen horror" |
| Periode | "90s", "jaren 80", "nineties", "after 2005", "voor 1990", "between 1990 and 2000", "newer than 2000" | jaartalfilter |
| Nieuw / oud | "recent", "nieuwer", "classics", "ouder", "niet te oud" | vanaf 2010 / tot 1979 / vanaf 1980 |
| Kwaliteit | "top rated", "goed beoordeeld", "at least 3.5 stars" | minimale gemiddelde score |
| Bekendheid | "hidden gems", "onbekende", "popular", "niet bekend" | minder / meer dan 50 ratings |
| Referentiefilm | "more like The Matrix", "iets zoals Toy Story" | film wordt extra profielfilm (+1) |
| Reset | "reset", "begin opnieuw" | alle wensen wissen |

Belangrijke details die je kan tonen:

- **De ontkenning geldt enkel voor de woorden erna**: "iets grappigs zonder horror" = wel komedie, geen horror. Uitzondering zijn vaste zinnen met de afkeer achteraan ("horror is niet mijn ding"): die worden eerst herschreven tot "geen horror".
- **Een jaartal wint van een vaag woord** in dezelfde deelzin: "newer than 2000" = vanaf 2000 (niet vanaf 2010), "90s classics" = 1990–1999.
- **Deelzinnen** worden gesplitst op leestekens en "en/maar/and/but": "geen drama maar wel actie" geeft twee aparte wensen.
- **Wensen stapelen** over berichten heen ("no horror" → "from the 90s" → beide actief) tot "reset".
- **Titels**: MovieLens schrijft "Matrix, The (1999)"; de agent normaliseert dat naar "the matrix" en probeert steeds kortere stukken tekst ("the matrix but newer" → "the matrix"). Bij gelijke titels wint de film met de meeste ratings.
- **Te weinig resultaten**: eerst aanvullen met populaire films die wél aan de wensen voldoen; daarna eventueel films die enkel de *zachte* wensen (score, bekendheid) missen. Genres en jaartallen worden nooit stilzwijgend genegeerd. De agent zegt telkens wat hij deed.

**Waarom geen taalmodel (LLM)?** Bewuste keuze: geen API-sleutel (dus geen extra secret in Azure), geen kosten per vraag op het studentenbudget, altijd beschikbaar tijdens de demo, en elk antwoord is te verklaren door één regel in `agent.py`. Beperking: de agent begrijpt enkel woorden en zinsbouw die in de regels staan. Acteurs of regisseurs kent hij niet: bij "comedy zonder Adam Sandler" houdt hij de wens die hij wél herkent (comedy) en negeert hij de rest. Herkent hij niets ("iets om bij te huilen"), dan zegt hij "I couldn't find a clear wish" in plaats van te gokken. Een gemiste zinsbouw oplossen is één regel of woord extra in `agent.py`, met een test erbij (zo kwamen "horror is niet mijn ding" en "nieuwer" erbij). De interpretatie zit in één functie (`interpret`), dus een LLM zou later enkel die stap kunnen vervangen.

## 3. Verschil baseline vs. gepersonaliseerd

### Offline evaluatie (kwantitatief)

Uitvoeren vanuit `film-recommender/`: `python -m app.evaluation` (±8 s).

**Opzet:** per gebruiker wordt willekeurig 20% van zijn ratings apart gehouden (testset, vaste seed 42). De recommenders leren enkel van de andere 80%. Elke recommender maakt per gebruiker een top-10 van nog niet geziene films. Een **treffer** is een film uit die top-10 die de gebruiker in de testset met ≥ 4 sterren beoordeelde.

Resultaat op 597 gebruikers (gebruikers zonder goede film in de testset tellen niet mee):

| Recommender | precision@10 | recall@10 | hit rate | coverage | personalisatie |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline van de app (hoogste gemiddelde, ≥ 20 ratings) | 0,028 | 0,018 | 0,219 | 0,003 | 0,287 |
| Referentie: meest beoordeelde films | 0,114 | 0,091 | 0,536 | 0,006 | 0,616 |
| **Gepersonaliseerd (item-based CF)** | **0,180** | **0,177** | **0,725** | **0,044** | **0,938** |

Hoe lees je dit?

- **precision@10**: van de 10 aanbevelingen was gemiddeld 1,8 een film die de gebruiker later goed vond, tegenover 0,3 bij de baseline: **6× beter**.
- **hit rate**: bij 73% van de gebruikers zat minstens één treffer in de top-10, tegenover 22%.
- **coverage**: de baseline beveelt in totaal amper 0,3% van de catalogus aan (iedereen krijgt dezelfde films); CF gebruikt 4,4%.
- **personalisatie**: 1 − gemiddelde overlap tussen de lijsten van twee gebruikers. 0,94 = twee gebruikers delen gemiddeld nog geen film.
- De **referentie "meest beoordeelde films"** is toegevoegd om eerlijk te zijn: dat is een veel sterkere niet-gepersonaliseerde baseline dan die van de app. Ook die wordt op elke metriek verslagen.

### Live in de webinterface (kwalitatief)

1. Open de app; de startpagina toont de **baseline** (voor iedereen dezelfde lijst).
2. Klik bij *Demo profiles* op **Sci-fi** → persoonlijke picks: *The Empire Strikes Back*, *Aliens*, *The Terminator*… met "Because you liked …".
3. Klik **Compare with baseline** → links de baseline, rechts de persoonlijke lijst; bovenaan hoeveel films beide lijsten delen (bij de demoprofielen 0 of 1 op 8).
4. Klik **Family & animation** en vergelijk opnieuw: de rechterkolom verandert volledig (*Shrek*, *The Incredibles*, *Aladdin*…), de linkerkolom niet.
5. Typ in *Ask CineMatch*: `no horror, something from the 90s`, dan `geen actie`, dan `reset`. De filters verschijnen als labels en blijven actief tot reset.
6. Geef een film in de resultaten een 👎: de lijst wordt meteen opnieuw berekend zonder gelijkaardige films.
7. Klik rechtsboven op **Dashboard**: de evaluatie hieronder als grafiek, en een live tabel die voor elk demoprofiel toont hoeveel van de persoonlijke top 8 ook in de baseline staat (0 of 1 op 8).

### Via de API (`/docs`)

| Aanvraag | Wat je ziet |
| --- | --- |
| `GET /recommendations/popular` | baseline, voor iedereen gelijk |
| `GET /users/1/recommendations` en `GET /users/2/recommendations` | twee verschillende lijsten voor twee echte MovieLens-gebruikers |
| `GET /users/1` | favoriete genres en hoogst beoordeelde films van gebruiker 1, om de aanbevelingen te verklaren |
| `POST /recommendations/compare` met `{"liked": [2571, 260, 1214]}` | baseline en persoonlijke lijst naast elkaar + `overlap` |
| `POST /agent/refine` met `{"message": "geen horror, jaren 90", "liked": [1]}` | antwoord, actieve filters en verfijnde lijst |

## 4. Dashboard (optioneel)

Code: [`film-recommender/app/static/dashboard.html`](../film-recommender/app/static/dashboard.html), [`dashboard.js`](../film-recommender/app/static/dashboard.js), endpoint `GET /stats` in [`main.py`](../film-recommender/app/main.py).

Wat je ziet op `/dashboard`:

| Onderdeel | Inhoud | Bron |
| --- | --- | --- |
| Kerncijfer | **6,4×** hogere precision@10 dan de baseline | offline evaluatie |
| Kerncijfers data en model | 100.836 ratings van 610 gebruikers, 9.742 films waarvan 2.269 in het model, 1,7% van de gebruiker × film-matrix gevuld, gelijkenismatrix van 20,6 MB | `GET /stats` |
| Offline evaluatie | per metriek één kaart met drie balken (baseline, meest beoordeeld, gepersonaliseerd) + knop *Table view* met alle cijfers | `data/evaluation.json` via `GET /stats` |
| Live controle | voor elk demoprofiel de persoonlijke top 3 en hoeveel films ook in de baseline-top 8 staan | `POST /recommendations/compare`, op het moment zelf |

**Hoe komen de evaluatiecijfers in Azure?**

```text
docker build (in GitHub Actions)
    -> RUN python -m app.evaluation --json data/evaluation.json   (±10 s, vaste seed 42)
    -> het JSON-bestand zit in de image
Container in Azure
    -> GET /stats leest data/evaluation.json (enkele ms)
    -> dashboard.js tekent kaarten, tabel en kerncijfers
```

Waarom tijdens de build en niet in de container? De evaluatie traint een tweede model en maakt 597 top-10-lijsten: ±7 s op een laptop, veel langer op 0,25 vCPU. Met 0–1 replica's zou dat na elke koude start opnieuw gebeuren. Het resultaat is altijd hetzelfde voor dezelfde code en data, dus het hoort bij de build. Lokaal zonder Docker bestaat het bestand niet; dan rekent de server het één keer uit bij de eerste aanvraag.

Ontwerpkeuzes:

- **Eén kaart per metriek** in plaats van één grafiek: de waarden lopen van 0,3% tot 94%; op één as zouden de kleine waarden onleesbaar worden.
- **Kleur met één betekenis**: gepersonaliseerd in het groene accent, de twee lijsten "voor iedereen" in grijs. De waarde staat naast elke balk en de knop *Table view* toont alles als tabel, dus niets hangt enkel van kleur of van de tooltip af.
- **Geen grafiekbibliotheek**: gewone HTML/CSS en ±230 regels JavaScript. Geen externe CDN tijdens de demo, niets extra om te beveiligen of uit te leggen.
- **Demoprofielen op één plek** (`static/demo-profiles.js`): de webinterface en het dashboard gebruiken exact dezelfde profielen.

## Tests

`python -m pytest -q` in `film-recommender/` (62 tests, ±10 s). Ze draaien ook in GitHub Actions vóór elke build en vóór elke deploy naar Azure.

- `tests/test_personalized.py` — CF op een mini-dataset met twee "smaakgroepen".
- `tests/test_agent.py` — elke interpretatieregel apart, plus het volledige agentgedrag (aanvullen, niets gevonden, lege profielen).
- `tests/test_evaluation.py` — de metrieken op een met de hand uitgerekend voorbeeld, en de 80/20-splitsing per gebruiker.
- `tests/test_api.py` — de endpoints op de echte data: verschillende profielen geven verschillende lijsten, filters worden gerespecteerd, `/stats` en `/dashboard` werken, en het bewaarde evaluatiebestand wordt gelezen in plaats van herberekend.
- **Kwaliteitspoort**: `test_offline_evaluation_shows_personalisation_beats_both_baselines` draait de volledige evaluatie en faalt als de personalisatie op één van de vijf metrieken niet beter scoort dan beide baselines. Een wijziging die de aanbevelingen slechter maakt, komt dus nooit tot in Azure.
