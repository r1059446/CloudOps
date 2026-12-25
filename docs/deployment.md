# Deployment naar Azure

CineMatch draait als container in Azure Container Apps. De Azure-resource is aangemaakt via de Azure Portal. De resourcegroep staat in West Europe; de Container App draait in Italy North, een regio die beschikbaar was onder het Azure for Students-regiobeleid.

## Live configuratie

| Instelling | Waarde |
| --- | --- |
| Subscription | Azure for Students |
| Resource group | `rg-cinematch` |
| Container App | `cinematch` |
| App-regio | Italy North |
| Omgevingstype | Standard / Workload Profiles |
| Workloadprofiel | Consumption |
| Container image | `ghcr.io/r1059446/cinematch:<commit-sha>` |
| CPU en geheugen | 0,25 vCPU en 0,5 GiB |
| Schaalbereik | 0-1 replica's |
| Ingress | Publiek HTTPS, doorgestuurd naar containerpoort 8000 |

De publieke URL is https://cinematch.livelybush-6be725f8.italynorth.azurecontainerapps.io (ook te vinden in Azure Portal, bij het overzicht van de Container App). De container bevat de MovieLens-data; de app gebruikt geen aparte database.

## CI/CD met GitHub Actions

Een push naar `main` start `.github/workflows/deploy.yml`. Eerst draait de job `test` de pytest-suite (recommenders en API op de echte data, plus een kwaliteitspoort: de personalisatie moet in de offline evaluatie beter scoren dan beide baselines); faalt een test, dan wordt er niets gedeployd. Daarna bouwt de workflow de Docker-image vanuit `film-recommender`. Tijdens die build draait ook de offline evaluatie (`python -m app.evaluation --json data/evaluation.json`), zodat het dashboard de cijfers uit de image leest. De workflow publiceert de image naar GitHub Container Registry (GHCR) met de commit-SHA als tag en werkt daarna de Container App bij naar die specifieke image-tag. Azure maakt hiervoor een nieuwe revision. Een push naar een andere branch of een pull request bouwt de image ter controle via `.github/workflows/build.yml`, zonder deze te publiceren.

De GHCR-image `ghcr.io/r1059446/cinematch` is publiek, zodat Azure de container kan ophalen. De werkende deployment bevestigt dat de Container App de image kan ophalen.

## GitHub-toegang tot Azure via OIDC

GitHub Actions meldt zich zonder client secret aan bij Azure via OpenID Connect (OIDC) en de user-assigned managed identity `github-cinematch`.

- De federatieve referentie vertrouwt alleen GitHub-repository `r1059446/CloudOps` op branch `main`.
- De managed identity heeft de rol **Contributor** op resourcegroep `rg-cinematch`.
- GitHub Actions gebruikt repository secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` en `AZURE_SUBSCRIPTION_ID`.
- De repository variables zijn `AZURE_RESOURCE_GROUP=rg-cinematch` en `AZURE_CONTAINER_APP=cinematch`.

Er staat geen Azure-wachtwoord of client secret in de repository. De Azure-login gebruikt een kortlevend OIDC-token van GitHub.

## Architectuur in één oogopslag

```text
Push naar main
    -> GitHub Actions draait de tests (incl. kwaliteitspoort personalisatie > baseline)
    -> GitHub Actions bouwt Docker-image (en rekent daarin de offline evaluatie uit)
    -> GHCR bewaart image met commit-SHA
    -> GitHub Actions meldt aan bij Azure via OIDC
    -> Azure Container Apps maakt een nieuwe revision
    -> Publieke HTTPS-URL serveert CineMatch
```

De Container App luistert intern op poort 8000. Azure ontvangt HTTPS-verkeer op de publieke URL en stuurt dit door naar die containerpoort.

## Resources van de personalisatie

Lokaal gemeten met dezelfde limieten als in Azure (`docker run --cpus 0.25 --memory 512m`):

- Geheugen: ±113 MiB van de 512 MiB, inclusief de film × film-gelijkenismatrix (±20 MB).
- Het model bouwen duurt ±1,8 s. Dat gebeurt bij het opstarten van de container (FastAPI-lifespan in `main.py`), vóór de eerste aanvraag wordt beantwoord. De volledige koude start duurt met deze limieten 8 à 13 s, vooral door het laden van Python en de bibliotheken (pandas, numpy, FastAPI). Daarna duurt een aanvraag 15–30 ms. Zo bouwen gelijktijdige aanvragen, zoals de zes die het dashboard tegelijk stuurt, nooit elk hun eigen model. (Zonder CPU-limiet duurt een volledige start lokaal ±3 s, Python en data inladen inbegrepen.)
- Er is dus geen grotere CPU- of geheugenconfiguratie nodig. De kosten blijven dezelfde als bij de baseline.
- Het dashboard (`/dashboard`) kost in Azure geen extra rekentijd voor de evaluatie: die zit als `data/evaluation.json` in de image (berekend tijdens de build in GitHub Actions). `GET /stats` leest enkel dat bestand.

## Kostenbeheer

- Azure for Students bood bij het instellen US$100 krediet; controleer het actuele saldo en de vervaldatum in Education Hub.
- De app gebruikt het Consumption-profiel met minimaal 0 en maximaal 1 replica. Bij nul draaiende replica's rekent Container Apps geen compute-verbruik voor de app aan. Consumption wordt afgerekend op CPU-/geheugengebruik per seconde en HTTP-verzoeken. Per subscription zijn momenteel elke kalendermaand de eerste 180.000 vCPU-seconden, 360.000 GiB-seconden en 2 miljoen HTTP-verzoeken gratis. Deze gratis hoeveelheden worden gedeeld met andere Container Apps in dezelfde subscription. Zie [Azure Container Apps billing](https://learn.microsoft.com/azure/container-apps/billing).
- Er is een maandelijks budget van 10 ingesteld op `rg-cinematch`, met e-mailmeldingen bij 80% en 100% werkelijk verbruik en 100% voorspeld verbruik. Het budget waarschuwt; het stopt de resources niet automatisch. Zie [Azure-budgetten maken](https://learn.microsoft.com/azure/cost-management-billing/costs/tutorial-acm-create-budgets).
- Andere gebruikte Azure-resources, zoals logopslag, kunnen kosten veroorzaken. Kosteninformatie kan vertraagd verschijnen; controleer daarom Cost Management en het resterende studentenkrediet.
- Wanneer de deployment niet meer nodig is, kan de resourcegroep `rg-cinematch` in Azure Portal worden verwijderd. Daarmee verdwijnen ook de Container App, omgeving en deploymentidentiteit.
