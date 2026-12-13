# CloudOps — CineMatch

## Start de volledige stack

Vereisten: Git en Docker Desktop (met Docker Compose).

Na het clonen van de CloudOps-repository start je de applicatie vanuit de hoofdmap:

```powershell
docker compose up --build
```

Open daarna **http://localhost:1111**. De interactieve API-documentatie staat op **http://localhost:1111/docs**. Stop de stack met `Ctrl+C`; verwijder de container daarna eventueel met `docker compose down`.

## Cloud deployment

De deployment naar Azure Container Apps en de CI/CD-configuratie vind je in [`docs/deployment.md`](docs/deployment.md). Een push naar `main` bouwt de containerimage en deployt die naar Azure zodra de GitHub Actions-secrets en -variabelen zijn ingesteld.

Standaard gebruikt Docker Compose hostpoort 1111 en stuurt die door naar poort 8000 in de container. Is 1111 bezet, kies dan zelf een beschikbare hostpoort. Kopieer de template naar `.env`, wijzig `PORT` naar jouw beschikbare poort en open daarna `http://localhost:<poort>`:

```powershell
Copy-Item .env.example .env
```

`.env` wordt door Git genegeerd. De huidige applicatie heeft geen API-sleutels of andere secrets nodig. Zet secrets voor toekomstige integraties uitsluitend in een lokale `.env` of in secrets van de CI/CD-omgeving; commit ze nooit.

## Personalisatie en AI-agent

- **Persoonlijke aanbevelingen**: geef films een 👍 of 👎 (of kies een demoprofiel) en klik *Show my picks*. CineMatch gebruikt item-based collaborative filtering op de MovieLens-ratings en toont bij elke film waarom ("Because you liked …").
- **Baseline vs. gepersonaliseerd**: *Compare with baseline* zet de lijst die iedereen ziet naast jouw persoonlijke lijst.
- **AI-agent**: typ in *Ask CineMatch* bijvoorbeeld "no horror, something from the 90s" of "iets zoals Toy Story maar nieuwer". De regelgebaseerde agent zet je tekst om in filters, onthoudt je wensen en legt uit wat hij deed.
- **Dashboard** (**http://localhost:1111/dashboard**, link rechtsboven): de offline evaluatie van baseline vs. gepersonaliseerd als grafiek en tabel, kerncijfers over de data en het model, en een live vergelijking per demoprofiel.

Uitleg van het algoritme, de agentregels, het dashboard en de evaluatie (personalisatie haalt een 6× hogere precision@10 dan de baseline) staat in [`docs/personalisatie.md`](docs/personalisatie.md). Het portfolio/logboek staat in [`docs/portfolio.md`](docs/portfolio.md).

## Opbouw

- `film-recommender/app/main.py` bevat de FastAPI-endpoints en serveert de webinterface.
- `film-recommender/app/data_loader.py` laadt de MovieLens-CSV-bestanden uit `data/`.
- `film-recommender/app/recommender.py` bevat de baseline-logica voor populaire, genre- en vergelijkbare films.
- `film-recommender/app/personalized.py` bevat de gepersonaliseerde recommender (item-based collaborative filtering).
- `film-recommender/app/agent.py` bevat de regelgebaseerde agent die aanbevelingen verfijnt op basis van tekst.
- `film-recommender/app/evaluation.py` vergelijkt baseline en personalisatie offline (`python -m app.evaluation`).
- `film-recommender/app/static/` bevat de webinterface en het dashboard (`dashboard.html`, `dashboard.js`); `demo-profiles.js` deelt de demoprofielen tussen beide.
- `film-recommender/Dockerfile` bouwt de applicatie als een niet-root container. De CSV-data wordt in de image opgenomen, zodat er geen aparte database of downloadstap nodig is. Tijdens de build draait ook de offline evaluatie; het resultaat (`data/evaluation.json`) zit in de image en voedt het dashboard.
- `compose.yaml` start de volledige lokale stack met één service en controleert de `/health`-endpoint.
- `.github/workflows/build.yml` draait de tests en bouwt daarna de Docker-image op feature branches en pull requests.
- `.github/workflows/deploy.yml` draait bij een push naar `main` eerst de tests; slagen die, dan bouwt en publiceert hij de image naar GHCR, zet hij de inkomende containerpoort op 8000 en deployt hij de image naar Azure Container Apps.

Meer details over endpoints en lokaal ontwikkelen staan in [`film-recommender/README.md`](film-recommender/README.md). De cursusintro, het projectvoorstel en feedback staan in [`docs/`](docs/).
