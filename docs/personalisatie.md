# Milestone 4 — Personalisatie

Dit document legt uit hoe CineMatch persoonlijke aanbevelingen maakt en hoe we aantonen dat dit beter werkt dan de baseline.

| Criterium milestone 4 | Waar zie je het? |
| --- | --- |
| Aanbevelingen zijn aantoonbaar gepersonaliseerd | `POST /recommendations/personalized`, `GET /users/{id}/recommendations`, sectie *Your taste profile* in de webinterface, tests in `tests/test_api.py` |
| Agent verfijnt aanbevelingen op basis van input | Zat in milestone 4 (commit `24f65fc`), op 25/12/2026 uit de app verwijderd, zie het [logboek](Logboek%20Cloud%26Ops.docx). Wat blijft: elke 👍/👎 herberekent de persoonlijke lijst meteen. |
| Verschil baseline vs. gepersonaliseerd | knop *Compare with baseline*, `POST /recommendations/compare`, offline evaluatie hieronder (`python -m app.evaluation`), dashboard op `/dashboard` |
| Portfolio grotendeels bijgewerkt | [logboek](Logboek%20Cloud%26Ops.docx) |
| Optioneel: dashboard | `/dashboard` (link rechtsboven in de app), `GET /stats`, zie [sectie 3](#3-dashboard-optioneel) |

## Waar wordt welke data verwerkt?

```text
data/ratings.csv (100.836 ratings van 610 gebruikers)
        │
        ├─► data_loader.load_movies()      → gemiddelde score + aantal ratings per film (baseline)
        │
        └─► personalized.ItemBasedRecommender
               1x bij het opstarten: film × film-gelijkenismatrix (2.269 × 2.269, ±20 MB)
               per aanvraag: profiel × gelijkenissen → score per film
```

- Alle data zit in de container image (`data/*.csv`); er is geen database.
- Het profiel van een bezoeker (duimpjes) staat **in de browser** (`localStorage`) en wordt bij elke aanvraag meegestuurd. De server bewaart niets per bezoeker. Dat past bij Azure Container Apps met 0–1 replica's: na het afschalen gaat er geen gebruikersdata verloren, want die stond nooit op de server.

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

## 2. Verschil baseline vs. gepersonaliseerd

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
5. Geef een film in de resultaten een 👎: de lijst wordt meteen opnieuw berekend zonder gelijkaardige films.
6. Klik rechtsboven op **Dashboard**: de evaluatie hieronder als grafiek, en een live tabel die voor elk demoprofiel toont hoeveel van de persoonlijke top 8 ook in de baseline staat (0 of 1 op 8).

### Via de API (`/docs`)

| Aanvraag | Wat je ziet |
| --- | --- |
| `GET /recommendations/popular` | baseline, voor iedereen gelijk |
| `GET /users/1/recommendations` en `GET /users/2/recommendations` | twee verschillende lijsten voor twee echte MovieLens-gebruikers |
| `GET /users/1` | favoriete genres en hoogst beoordeelde films van gebruiker 1, om de aanbevelingen te verklaren |
| `POST /recommendations/compare` met `{"liked": [2571, 260, 1214]}` | baseline en persoonlijke lijst naast elkaar + `overlap` |

## 3. Dashboard (optioneel)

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

`python -m pytest -q` in `film-recommender/` (24 tests, ±10 s). Ze draaien ook in GitHub Actions vóór elke build en vóór elke deploy naar Azure.

- `tests/test_personalized.py` — CF op een mini-dataset met twee "smaakgroepen".
- `tests/test_evaluation.py` — de metrieken op een met de hand uitgerekend voorbeeld, en de 80/20-splitsing per gebruiker.
- `tests/test_api.py` — de endpoints op de echte data: verschillende profielen geven verschillende lijsten, een leeg profiel valt terug op de baseline, `/stats` en `/dashboard` werken, en het bewaarde evaluatiebestand wordt gelezen in plaats van herberekend.
- **Kwaliteitspoort**: `test_offline_evaluation_shows_personalisation_beats_both_baselines` draait de volledige evaluatie en faalt als de personalisatie op één van de vijf metrieken niet beter scoort dan beide baselines. Een wijziging die de aanbevelingen slechter maakt, komt dus nooit tot in Azure.
