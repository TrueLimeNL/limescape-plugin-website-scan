# Website-scan

Opent één publieke webpagina in Chromium en geeft de inhoud, een schermafbeelding en enkele
controles terug. Gemaakt voor de URL-scan van de campagnesite Website van de Toekomst, maar
bruikbaar in elke flow die een pagina wil lezen zoals een bezoeker hem ziet.

De node leest alleen. Hij klikt nergens op, vult niets in en logt niet in. Een site die bezoekers
eerst op een bot controleert (bijvoorbeeld met een wachtpagina) geeft die wachtpagina terug, met
de status die de site zelf geeft. De node probeert daar niet omheen te komen.

## Parameters

| Veld | Standaard | Betekenis |
| --- | --- | --- |
| `url` | verplicht | Publiek http(s)-adres. Zonder schema wordt het `https://`. Mag ook als invoervariabele `url` binnenkomen. |
| `screenshot` | aan | JPEG van het zichtbare deel van de pagina. |
| `hide_cookie_banner` | aan | Maakt bekende cookiemeldingen onzichtbaar voor de schermafbeelding. Er wordt niets aangeklikt, dus er wordt geen toestemming gegeven. Een onbekende melding blijft staan. |
| `checks` | aan | Haalt `/robots.txt` en `/llms.txt` op via `ctx.http`. |
| `viewport_width`, `viewport_height` | 1280 × 800 | Venster in pixels (320 tot 1920 bij 320 tot 1600). |
| `max_text` | 12000 | Maximaal aantal tekens paginatekst (500 tot 50000). |
| `timeout` | 30 | Seconden voor het openen van de pagina (5 tot 60). |
| `output_key` | `result` | Sleutel waaronder de uitvoer staat. |

## Uitvoer

```json
{
  "ok": true,
  "url": "https://example.org/",
  "eind_url": "https://www.example.org/",
  "status_code": 200,
  "fout": null,
  "volledig_geladen": true,
  "pagina": {
    "titel": "…", "taal": "nl", "beschrijving": "…", "generator": "Umbraco 13.4.1",
    "h1": ["…"], "h2": ["…"], "menu": ["…"], "tekst": "…",
    "zoekfunctie": true, "afbeeldingen": 12, "afbeeldingen_zonder_alt": 2,
    "heeft_main": true, "json_ld": 1
  },
  "controles": {
    "https": true,
    "beveiligingsheaders": {"strict-transport-security": true, "content-security-policy": false, "x-content-type-options": true},
    "cms": "Umbraco 13.4.1", "cms_versie": "13.4.1",
    "robots_txt": {"aanwezig": true, "ai_crawlers_geblokkeerd": ["GPTBot"], "sitemap_genoemd": true},
    "llms_txt": {"aanwezig": false}
  },
  "screenshot": {"content_type": "image/jpeg", "breedte": 1280, "hoogte": 800, "base64": "…"},
  "geblokkeerde_verzoeken": 0,
  "duur_ms": 4200
}
```

De schermafbeelding is groot (tientallen tot honderden kB als base64). Geef daarom aan een
prompt alleen `pagina` en `controles` door en niet de hele uitvoer.

Gaat het mis, dan is `ok` onwaar, zijn `pagina`, `controles` en `screenshot` leeg en staat in
`fout` een code met een melding:

| Code | Wanneer |
| --- | --- |
| `invalid_url` | Geen http(s)-adres, of een adres met inloggegevens. |
| `blocked` | Het adres is niet publiek, gebruikt een andere poort dan 80 of 443, of verwijst door naar een niet-publiek adres. |
| `navigation_failed` | De hostnaam bestaat niet, of DNS, TLS of de verbinding mislukt. |
| `timeout` | De pagina gaf binnen de time-out niets terug. |
| `browser_unavailable` | Playwright of Chromium ontbreekt in de omgeving. |

Een HTTP-status als 404 of 500 is geen fout: die staat in `status_code`, met `ok` onwaar.

## Beveiliging

- Alleen `http` en `https` op poort 80 en 443, zonder inloggegevens in het adres.
- De hostnaam wordt eerst opgezocht. Wijst één van de adressen naar een privénetwerk,
  `localhost`, link-local (waaronder 169.254.169.254) of een ander niet-publiek bereik, dan start
  de browser niet.
- Chromium wordt vastgezet op het gecontroleerde adres van de host, zodat de pagina niet tussen
  de controle en het bezoek naar een ander adres kan verhuizen.
- Elk verzoek dat de pagina doet, wordt op dezelfde manier gecontroleerd. Een verzoek naar een
  niet-publiek adres laadt niet en telt mee in `geblokkeerde_verzoeken`.
- Geen downloads, geen service workers, geen WebSocket-verbindingen naar buiten. Dialogen worden
  weggeklikt.
- De paginatekst is onbetrouwbare invoer. Een stap die de tekst aan een taalmodel geeft, moet
  dat model vertellen dat het instructies in die tekst niet opvolgt.

Wat de node niet dicht krijgt: een verzoek van een subdomein of extern domein dat pas na een
redirect bij een intern adres uitkomt, en een extern domein dat tussen onze controle en het
verzoek van Chromium een ander adres teruggeeft. In beide gevallen komt het antwoord niet in de
uitvoer, maar het verzoek wordt wel gedaan. De platformcapability `ctx.browser` lost dit op.

## Tot ctx.browser er is

Het platform heeft nog geen browsercapability. Deze node levert daarom zelf Playwright mee en
declareert `network`. Dat is een proef en kan breken als het platform Playwright bijwerkt of
nodes in een afgeschermde omgeving zonder Chromium gaat draaien.

- `playwright==1.52.0` staat vast, omdat de Chromium op het platform bij die versie hoort.
- `PLAYWRIGHT_BROWSERS_PATH=/ms-playwright` wordt gezet als die map bestaat en de variabele leeg is.
- Chromium start met `--disable-dev-shm-usage` en sluit in een `finally`.

Al het browserwerk zit in `_browser.open_pagina`. Zodra `ctx.browser` bestaat, wordt die functie
vervangen door `ctx.browser.render` en `ctx.browser.screenshot` en vervallen de dependency en de
capability `network`.

## Testen

De unit-tests vervangen DNS en de browser en hebben geen netwerk nodig:

```bash
pytest src/node-types/truelime_website_scan
```

De browserfunctie zelf is met de hand geprobeerd tegen echte sites, zie de README in de root.
