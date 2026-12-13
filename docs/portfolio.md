# Portfolio / logboek — CineMatch

Project: film-recommendation engine (Cloud & Ops + AI), cloudplatform Azure, certificaat AZ-900.

> ✍️ = zelf aan te vullen. Uren, persoonlijke ervaringen en reflectie kan enkel de student zelf invullen.

## Planning

| Deadline | Mijlpaal | Inhoud | Status |
| --- | --- | --- | --- |
| 30/09/2026 | Projectvoorstel | Azure, filmrecommender, AZ-900 | ✅ ingediend |
| 16/10/2026 | Milestone 1 | Lokale baseline: data inladen, populaire/genre/vergelijkbare films, FastAPI-endpoints | ✅ |
| 13/11/2026 | Milestone 2 | Docker, docker compose, README, `.env`-aanpak, GitHub Actions build | ✅ |
| 04/12/2026 | Milestone 3 | Azure Container Apps, CI/CD bij push naar `main`, OIDC, budgetalert | ✅ |
| 18/12/2026 | Milestone 4 | Personalisatie (item-based CF), AI-agent, evaluatie baseline vs. gepersonaliseerd, optioneel dashboard, portfolio | ✅ code klaar, deploy via push naar `main` |
| Examenperiode | Eindpresentatie | Live demo + uitleg architectuur, kosten, personalisatie | ⏳ |

Nog te doen na milestone 4:

- [x] Optioneel: dashboard op `/dashboard`: evaluatiecijfers baseline vs. gepersonaliseerd, kerncijfers data/model en een live vergelijking per demoprofiel (zie [`personalisatie.md`](personalisatie.md#4-dashboard-optioneel)).
- [ ] Push naar `main` en controleren dat de nieuwe versie live staat (tests → build → deploy), ook `/dashboard` op de publieke URL.
- [ ] Kostenoverzicht in Azure Cost Management bekijken en noteren voor de presentatie.
- [ ] AZ-900 afronden en certificaat toevoegen (zie onder). ✍️
- [ ] Presentatie en demoscenario voorbereiden (zie [`personalisatie.md`](personalisatie.md#live-in-de-webinterface-kwalitatief)).

## Tijdlijn uit de Git-geschiedenis

| Datum | Commit | Wat |
| --- | --- | --- |
| 02/10/2026 | `ba7b650`, `8a2337e` | Repository aangemaakt |
| 16/10/2026 | `0e456ba` | Eerste versie: baseline-recommender + API (milestone 1) |
| 03/11/2026 | `801b4d8` | Containerisatie en build-pipeline (milestone 2) |
| 11/11/2026 | `bdf843f`, `b6e05e8` | Opruimen, dev-dependencies apart van runtime |
| 13/11/2026 | `7dddccf` | README bijgewerkt |
| 02/12/2026 | `2afc1f6` | Azure Container Apps CI/CD (milestone 3) |
| 03/12/2026 | `9aa4147`, `5432786` | Kleine aanpassingen, zoekresultaten |
| 12/2026 | — | Milestone 4: personalisatie, agent, evaluatie, tests in CI, portfolio |
| 12/2026 | — | Optioneel dashboard, evaluatie tijdens `docker build`, kwaliteitspoort in de tests |

## Timesheets ✍️

Vul per werksessie aan wat gepland was, wat er effectief gebeurde en hoe lang het duurde.

| Datum | Gepland | Effectief gedaan | Uren | Vastgelopen? / Ging vlot? |
| --- | --- | --- | ---: | --- |
| ✍️ | Milestone 1 | Baseline + FastAPI | ✍️ | ✍️ |
| ✍️ | Milestone 2 | Dockerfile, compose, build-workflow | ✍️ | ✍️ |
| ✍️ | Milestone 3 | Azure Container Apps, OIDC, budget | ✍️ | ✍️ |
| ✍️ | Milestone 4 | Item-based CF, agent, evaluatie, UI | ✍️ | ✍️ |

## Waar liep het vast, wat ging vlot?

Technische hindernissen die in het project zelf terug te vinden zijn:

- **Azure-regio** — onder het Azure for Students-regiobeleid was niet elke regio toegelaten; de Container App draait daarom in Italy North, de resourcegroep in West Europe (zie [`deployment.md`](deployment.md)).
- **Personalisatie leek eerst slechter dan een simpele baseline** — de klassieke *adjusted cosine* haalde een lagere precision (0,090) dan "toon gewoon de meest beoordeelde films" (0,114). Door varianten offline te vergelijken bleek gewone cosine met enkel de films boven het eigen gemiddelde veel beter (0,180). Les: meten in plaats van aannemen, en de baseline eerlijk kiezen.
- **Aanbevelingen van al geziene films** — films die een gebruiker slecht beoordeelde zaten niet in zijn profiel en werden dus terug aanbevolen; opgelost met een `exclude`-parameter (precision steeg van 0,123 naar 0,180).
- **Agent en spreektaal** — "horror is niet mijn ding" werd gelezen als een wens vóór horror (de ontkenning staat ná het genre), en "nieuwer" stond niet in de woordenlijst, waardoor het README-voorbeeld "iets zoals Toy Story maar nieuwer" geen jaarfilter gaf. Opgelost met één herschrijfregel en extra woorden, telkens met een test. Les: een regelgebaseerde agent testen met zinnen zoals echte gebruikers ze typen.
- **Lokale Python-omgeving in OneDrive** — de `.venv` in de OneDrive-map raakte beschadigd (bestanden met null-bytes door synchronisatie). Tip: maak de venv buiten OneDrive aan, of laat OneDrive de map `.venv` niet synchroniseren.

✍️ Persoonlijke aanvulling: wat kostte meer tijd dan gepland, wat ging sneller, waar heb je hulp gevraagd?

## Technische keuzes

| Keuze | Waarom |
| --- | --- |
| **FastAPI** | Automatische OpenAPI-documentatie op `/docs` (handig voor demo en testen), validatie van invoer via Pydantic. |
| **pandas + numpy, geen database** | 100k ratings passen ruim in het geheugen (container gebruikt ±113 MiB van 512 MiB). Een database zou extra kosten en beheer vragen zonder voordeel. |
| **Item-based collaborative filtering** | Techniek uit het AI-vak; goed uit te leggen ("wie X goed vond, vond ook Y goed"); werkt meteen voor nieuwe bezoekers zodra ze enkele films leuk vinden; licht genoeg voor 0,25 vCPU. Gekozen variant onderbouwd met offline evaluatie. |
| **Regelgebaseerde agent i.p.v. LLM** | Geen API-sleutel of secret nodig, geen kosten per vraag, altijd beschikbaar tijdens de demo, elk antwoord verklaarbaar. Beperking: begrijpt enkel zinnen die in de regels passen. |
| **Profiel in de browser (`localStorage`)** | De server blijft stateless: past bij schalen naar 0 replica's en vraagt geen database of login. Er wordt geen persoonsgegeven op de server bewaard. |
| **Docker, niet-root gebruiker, data in de image** | `git clone` + `docker compose up --build` = volledige stack; geen downloadstap; kleinere aanvalsoppervlakte. |
| **GitHub Actions: tests → build → deploy** | Een fout in de recommender of agent stopt de pipeline vóór de deploy naar Azure. |
| **Kwaliteitspoort in de tests** | Eén test draait de volledige offline evaluatie en faalt als de personalisatie niet beter scoort dan beide baselines: een wijziging die de aanbevelingen slechter maakt, raakt niet tot in Azure. |
| **Offline evaluatie tijdens `docker build`** | Het resultaat is altijd hetzelfde voor dezelfde code en data (vaste seed), dus het hoort bij de build. De container in Azure (0,25 vCPU, schaalt naar 0) hoeft het niet na elke koude start opnieuw uit te rekenen; het dashboard leest `data/evaluation.json`. |
| **Dashboard zonder grafiekbibliotheek** | Gewone HTML/CSS/JavaScript: geen externe CDN tijdens de demo en niets extra om uit te leggen. Eén kaart per metriek omdat de waarden te ver uiteen liggen voor één as; waarden naast de balken en een tabelweergave, zodat niets enkel van kleur afhangt. |
| **Azure Container Apps, Consumption, 0–1 replica's** | Betalen per gebruik; bij geen verkeer schaalt de app naar 0. Nadeel: eerste aanvraag na stilte is trager (cold start: de container start en bouwt het model, ±2 s op 0,25 vCPU). Het model wordt bij het opstarten gebouwd, niet per aanvraag, zodat gelijktijdige aanvragen het niet elk opnieuw bouwen. |
| **Publieke image op GHCR** | Azure kan de image ophalen zonder registry-wachtwoord; kan veilig omdat er geen secrets in de image zitten. |
| **OIDC + managed identity** | Geen Azure-wachtwoord of client secret in GitHub; kortlevende tokens, enkel geldig voor `main`. |
| **Budget met alerts** | Waarschuwing bij 80%/100% verbruik van het maandbudget; past bij het beperkte studentenkrediet. |

## Leerpad en certificaat ✍️

- AZ-900 (Microsoft Azure Fundamentals): ✍️ gevolgde modules, datum examen, link of afbeelding van het certificaat.

## Reflectie ✍️

Enkele vragen om je reflectie te structureren:

- Wat begrijp je nu over DevOps (CI/CD, containers, cloud) dat je bij de start van het semester nog niet begreep?
- Welke keuze zou je met de kennis van nu anders maken, en waarom?
- Hoe heb je AI-tools gebruikt, en hoe heb je gecontroleerd dat je de code begrijpt en kan uitleggen?
- Wat neem je mee naar een volgend project?
