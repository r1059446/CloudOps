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

De publieke URL staat in Azure Portal bij het overzicht van de Container App. De container bevat de MovieLens-data; de app gebruikt geen aparte database.

## CI/CD met GitHub Actions

Een push naar `main` start `.github/workflows/deploy.yml`. De workflow bouwt de Docker-image vanuit `film-recommender`, publiceert deze naar GitHub Container Registry (GHCR) met de commit-SHA als tag en werkt daarna de Container App bij naar die specifieke image-tag. Azure maakt hiervoor een nieuwe revision. Een push naar een andere branch of een pull request bouwt de image ter controle via `.github/workflows/build.yml`, zonder deze te publiceren.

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
    -> GitHub Actions bouwt Docker-image
    -> GHCR bewaart image met commit-SHA
    -> GitHub Actions meldt aan bij Azure via OIDC
    -> Azure Container Apps maakt een nieuwe revision
    -> Publieke HTTPS-URL serveert CineMatch
```

De Container App luistert intern op poort 8000. Azure ontvangt HTTPS-verkeer op de publieke URL en stuurt dit door naar die containerpoort.

## Kostenbeheer

- Azure for Students bood bij het instellen US$100 krediet; controleer het actuele saldo en de vervaldatum in Education Hub.
- De app gebruikt het Consumption-profiel met minimaal 0 en maximaal 1 replica. Bij nul draaiende replica's rekent Container Apps geen compute-verbruik voor de app aan. Consumption wordt afgerekend op CPU-/geheugengebruik per seconde en HTTP-verzoeken. Per subscription zijn momenteel elke kalendermaand de eerste 180.000 vCPU-seconden, 360.000 GiB-seconden en 2 miljoen HTTP-verzoeken gratis. Deze gratis hoeveelheden worden gedeeld met andere Container Apps in dezelfde subscription. Zie [Azure Container Apps billing](https://learn.microsoft.com/azure/container-apps/billing).
- Er is een maandelijks budget van 10 ingesteld op `rg-cinematch`, met e-mailmeldingen bij 80% en 100% werkelijk verbruik en 100% voorspeld verbruik. Het budget waarschuwt; het stopt de resources niet automatisch. Zie [Azure-budgetten maken](https://learn.microsoft.com/azure/cost-management-billing/costs/tutorial-acm-create-budgets).
- Andere gebruikte Azure-resources, zoals logopslag, kunnen kosten veroorzaken. Kosteninformatie kan vertraagd verschijnen; controleer daarom Cost Management en het resterende studentenkrediet.
- Wanneer de deployment niet meer nodig is, kan de resourcegroep `rg-cinematch` in Azure Portal worden verwijderd. Daarmee verdwijnen ook de Container App, omgeving en deploymentidentiteit.
