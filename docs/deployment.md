# Deployment naar Azure

CineMatch draait als container in **Azure Container Apps** in het Consumption-plan. De app heeft publieke HTTPS-ingress op poort 8000 en kan naar nul replicas schalen wanneer niemand de app gebruikt. GitHub Actions bouwt bij elke push naar `main` een image, publiceert die naar GitHub Container Registry (GHCR) en werkt de Azure Container App bij.

## 1. Azure-resources aanmaken

Installeer de [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) en voer in PowerShell uit:

```powershell
az login
az extension add --name containerapp --upgrade
az group create --name rg-cinematch --location westeurope
az containerapp up `
  --name cinematch `
  --resource-group rg-cinematch `
  --location westeurope `
  --image mcr.microsoft.com/azuredocs/containerapps-helloworld:latest `
  --ingress external `
  --target-port 80
az containerapp update `
  --name cinematch `
  --resource-group rg-cinematch `
  --min-replicas 0 `
  --max-replicas 2 `
  --cpu 0.25 `
  --memory 0.5Gi
```

De hello-world-image is alleen een tijdelijke image om de Container App en de omgeving aan te maken. De eerste geslaagde GitHub Actions-deployment vervangt die door CineMatch. De app gebruikt geen database; de MovieLens-data zit in de image.

## 2. GitHub Actions toegang geven tot Azure

Gebruik [OpenID Connect (OIDC)](https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect), zodat er geen Azure-wachtwoord of client secret in GitHub nodig is.

1. Maak in Microsoft Entra ID een **App registration** aan.
2. Open **Certificates & secrets → Federated credentials → Add credential → GitHub Actions deploying Azure resources**. Kies account `r1059446`, repository `CloudOps`, branch `main` en audience `api://AzureADTokenExchange`.
3. Open de resource group `rg-cinematch` in Azure Portal, kies **Access control (IAM) → Add role assignment**, ken de rol **Contributor** toe aan de service principal van die app registration.
4. Voeg in GitHub bij **Settings → Secrets and variables → Actions** deze repository secrets toe:

   - `AZURE_CLIENT_ID`: Application (client) ID van de app registration
   - `AZURE_TENANT_ID`: Directory (tenant) ID
   - `AZURE_SUBSCRIPTION_ID`: ID van de Azure-subscription

5. Voeg bij **Variables** deze repository variables toe:

   - `AZURE_RESOURCE_GROUP`: `rg-cinematch`
   - `AZURE_CONTAINER_APP`: `cinematch`

De workflow gebruikt deze waarden alleen bij pushes naar `main`. OIDC is hiervoor geconfigureerd met de federated credential; maak geen client secret aan.

## 3. GHCR-image publiek maken

De workflow publiceert de image als `ghcr.io/r1059446/cinematch` met zowel een commit-tag als `latest`. Azure moet de image anoniem kunnen downloaden; [publieke GHCR-images zijn anoniem toegankelijk](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#pulling-container-images).

Na de eerste push naar `main` verschijnt het package **cinematch** onder GitHub → **Packages**. Open de package-instellingen, kies **Change visibility**, maak het package **Public**, en bevestig. Start daarna de workflow-run opnieuw zodat Azure een nieuwe revision ophaalt. Als de package nog private is, kan Azure de image niet starten, ook wanneer de workflow zelf de update-opdracht heeft uitgevoerd. Vanaf dan bouwt en deployt iedere push naar `main` automatisch.

De eerste workflow-run kan stoppen bij Azure-login als de GitHub-secrets of federated credential nog ontbreken. Publiceer eerst de image, maak het package publiek, vul de Azure-configuratie in en herhaal daarna de run. Een geslaagde run toont de publieke HTTPS-URL in de joblog. Controleer die URL en `/health`.

## Architectuur en uitleg

```text
Git push naar main
       │
       ▼
GitHub Actions ── bouwt Docker-image ──► GHCR (publiek, tag = commit-SHA)
       │                                      │
       └── OIDC-login bij Azure               │ image pull
                         │                    ▼
                         └────────────► Azure Container Apps
                                          publieke HTTPS-ingress :443
                                          └─ container luistert op :8000
```

Container Apps ontvangt HTTPS-verkeer op de publieke URL en stuurt het door naar poort 8000 in de container. De container start FastAPI/Uvicorn en laadt de MovieLens-CSV's uit zijn image. Bij een deployment maakt Azure een nieuwe revision van de app; de workflow verwijst daarbij naar de image met de commit-SHA. GHCR bewaart de image, terwijl de GitHub Actions OIDC-identiteit alleen deployrechten krijgt op deze resource group.

## Kosten beheren

- Gebruik het Consumption-plan, `min-replicas 0` en `max-replicas 2`. Bij nul replicas maakt Container Apps geen compute-usagekosten voor die app. Azure geeft per subscription per maand een gratis verbruikstegoed voor Container Apps; dit geldt gezamenlijk voor apps op die subscription en is geen garantie dat alle Azure-kosten nul zijn.
- De huidige Container Apps-gratisgrenzen zijn per subscription per kalendermaand 180.000 vCPU-seconden, 360.000 GiB-seconden en 2 miljoen HTTP-requests. Ze worden gedeeld met andere Container Apps in die subscription. Controleer ook Log Analytics-verbruik: logopslag en -ingestie kunnen afzonderlijk kosten veroorzaken. Zie [Billing in Azure Container Apps](https://learn.microsoft.com/azure/container-apps/billing) en [Azure Monitor-kosten](https://learn.microsoft.com/azure/azure-monitor/cost-usage).
- Stel in **Cost Management + Billing → Budgets** een maandbudget in op de resource group, bijvoorbeeld €5 of een bedrag dat bij je resterende studentenkrediet past. Voeg e-mailmeldingen toe voor werkelijk verbruik op 50%, 80% en 100%, plus een voorspelde melding op 100%. Een budget waarschuwt, maar stopt resources niet automatisch. Zie [Create and manage budgets](https://learn.microsoft.com/azure/cost-management-billing/costs/tutorial-acm-create-budgets).
- Als het project niet meer online hoeft te staan, verwijder dan de volledige resource group:

  ```powershell
  az group delete --name rg-cinematch --yes --no-wait
  ```

Budget- en factuurgegevens kunnen vertraagd binnenkomen. Controleer de actuele kosten in de Azure Portal en laat de resource group niet staan nadat je het project hebt afgerond.
