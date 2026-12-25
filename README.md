# CloudOps — CineMatch

**Live:** https://cinematch.livelybush-6be725f8.italynorth.azurecontainerapps.io ([dashboard](https://cinematch.livelybush-6be725f8.italynorth.azurecontainerapps.io/dashboard)). Na een stille periode kan de eerste keer laden 10 seconden of langer duren, omdat de app dan opnieuw opstart.

## Start de volledige stack

Vereisten: Git en Docker Desktop (met Docker Compose).

Clone de CloudOps-repository en ga naar de hoofdmap:

```powershell
git clone https://github.com/r1059446/CloudOps.git
cd CloudOps
```

Start daarna de applicatie vanuit de hoofdmap:

```powershell
docker compose up --build
```

Open daarna **http://localhost:1111**. De interactieve API-documentatie staat op **http://localhost:1111/docs**. Stop de stack met `Ctrl+C`; verwijder de container daarna eventueel met `docker compose down`.

Standaard gebruikt Docker Compose hostpoort 1111 en stuurt die door naar poort 8000 in de container. Is 1111 bezet, kies dan zelf een beschikbare hostpoort. Kopieer de template naar `.env`, wijzig `PORT` naar jouw beschikbare poort en open daarna `http://localhost:<poort>`:

```powershell
Copy-Item .env.example .env
```

`.env` wordt door Git genegeerd. De huidige applicatie heeft geen API-sleutels of andere secrets nodig. Zet secrets voor toekomstige integraties uitsluitend in een lokale `.env` of in secrets van de CI/CD-omgeving; commit ze nooit.

## Endpoints

De volledige, interactieve beschrijving staat op `/docs`.

| Endpoint | Soort | Wat |
| --- | --- | --- |
| `GET /recommendations/popular` | baseline | hoogste gemiddelde score, voor iedereen gelijk |
| `GET /recommendations/genre/{genre}` | baseline | beste films binnen een genre |
| `GET /recommendations/similar/{movie_id}` | baseline | films die genres delen met een film |
| `POST /recommendations/personalized` | gepersonaliseerd | persoonlijke picks voor `{"liked": [...], "disliked": [...]}` |
| `POST /recommendations/compare` | vergelijking | baseline en persoonlijke picks naast elkaar, met `overlap` |
| `GET /users/{user_id}` | gepersonaliseerd | profiel van een MovieLens-gebruiker (favoriete genres, topfilms) |
| `GET /users/{user_id}/recommendations` | gepersonaliseerd | persoonlijke picks voor een MovieLens-gebruiker |
| `GET /stats` | dashboard | kerncijfers over data en model + resultaat van de offline evaluatie |
| `GET /dashboard` | dashboard | de dashboardpagina (baseline vs. gepersonaliseerd in cijfers) |
| `GET /movies?query=` | zoeken | films zoeken op titel |
| `GET /genres`, `GET /health` | hulp | genrelijst, healthcheck |

## Opbouw

- `film-recommender/app/main.py` bevat de FastAPI-endpoints en serveert de webinterface.
- `film-recommender/app/data_loader.py` laadt de MovieLens-CSV-bestanden uit `data/`.
- `film-recommender/app/recommender.py` bevat de baseline-logica voor populaire, genre- en vergelijkbare films.
- `film-recommender/app/personalized.py` bevat de gepersonaliseerde recommender (item-based collaborative filtering).
- `film-recommender/app/evaluation.py` vergelijkt baseline en personalisatie offline.
- `film-recommender/app/static/` bevat de webinterface en het dashboard (HTML, CSS, JavaScript, zonder externe bibliotheken). Het smaakprofiel van een bezoeker blijft in de browser (`localStorage`). `demo-profiles.js` bevat de demoprofielen voor beide pagina's.
- `film-recommender/Dockerfile` bouwt de applicatie als een niet-root container. De CSV-data wordt in de image opgenomen, zodat er geen aparte database of downloadstap nodig is. Tijdens de build draait `python -m app.evaluation --json data/evaluation.json`; het dashboard leest dat bestand, zodat de container de evaluatie niet zelf hoeft uit te rekenen.
- `compose.yaml` start de volledige lokale stack met één service en controleert de `/health`-endpoint.
- `.github/workflows/build.yml` draait de tests en bouwt de Docker-image op feature branches en pull requests.
- `.github/workflows/deploy.yml` draait bij een push naar `main` de tests, bouwt en publiceert de image naar GHCR en deployt die naar Azure Container Apps.

## Lokaal ontwikkelen en testen

Vanuit de hoofdmap (Python 3.12). Maak de virtuele omgeving bij voorkeur buiten een OneDrive-map, want synchronisatie kan bestanden in `.venv` beschadigen.

```powershell
cd film-recommender
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest -q                      # 24 tests (±10 s)
python -m app.evaluation                 # baseline vs. gepersonaliseerd (±10 s)
uvicorn app.main:app --reload            # http://localhost:8000 en /dashboard
```

Zonder Docker bestaat `data/evaluation.json` niet; het dashboard rekent de evaluatie dan één keer uit bij de eerste aanvraag (±10 s), daarna is ze in het geheugen bewaard.

Zie [`docs/personalisatie.md`](docs/personalisatie.md) voor de uitleg van personalisatie en evaluatie, en [`docs/deployment.md`](docs/deployment.md) voor de Azure-inrichting, CI/CD en kostenbeheersing. Het portfolio/logboek staat in [`docs/Logboek_CloudOps.docx`](docs/Logboek_CloudOps.docx).
