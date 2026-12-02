# CloudOps — CineMatch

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

Open daarna **http://localhost:8000**. De interactieve API-documentatie staat op **http://localhost:8000/docs**. Stop de stack met `Ctrl+C`; verwijder de container daarna eventueel met `docker compose down`.

De optionele `.env.example` bevat alleen de hostpoort. Standaard is dat poort 8000, maar je kunt zelf een beschikbare poort kiezen. Is poort 8000 al bezet, kopieer het bestand dan naar `.env` en pas `PORT` aan naar een beschikbare poort:

```powershell
Copy-Item .env.example .env
```

`.env` wordt door Git genegeerd. De huidige applicatie heeft geen API-sleutels of andere secrets nodig. Zet secrets voor toekomstige integraties uitsluitend in een lokale `.env` of in secrets van de CI/CD-omgeving; commit ze nooit.

## Opbouw

- `app/main.py` bevat de FastAPI-endpoints en serveert de webinterface.
- `app/data_loader.py` laadt de MovieLens-CSV-bestanden uit `data/`.
- `app/recommender.py` bevat de baseline-logica voor populaire, genre- en vergelijkbare films.
- `Dockerfile` bouwt de applicatie als een niet-root container. De CSV-data wordt in de image opgenomen, zodat er geen aparte database of downloadstap nodig is.
- `../compose.yaml` start de volledige lokale stack met één service en controleert de `/health`-endpoint.
- `../.github/workflows/build.yml` bouwt de Docker-image op feature branches en pull requests.
- `../.github/workflows/deploy.yml` bouwt en publiceert bij een push naar `main` de image naar GHCR en deployt die naar Azure Container Apps.

Zie [`../docs/deployment.md`](../docs/deployment.md) voor de Azure-inrichting, CI/CD en kostenbeheersing.
