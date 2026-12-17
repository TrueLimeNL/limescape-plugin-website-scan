# Website-scan

Opent één publieke webpagina in Chromium en geeft de inhoud, een schermafbeelding en enkele
controles terug. Gemaakt voor de URL-scan van de campagnesite Website van de Toekomst, maar
bruikbaar in elke flow die een pagina wil lezen zoals een bezoeker hem ziet.

De node leest. Hij vult niets in en logt niet in. De enige klik is die op een knop van een
cookiemelding, als die melding niet te verbergen is (zie hieronder). Een site die bezoekers
eerst op een bot controleert (bijvoorbeeld met een wachtpagina) geeft die wachtpagina terug, met
de status die de site zelf geeft. De node probeert daar niet omheen te komen.

## Parameters

| Veld | Standaard | Betekenis |
| --- | --- | --- |
| `url` | verplicht | Publiek http(s)-adres. Zonder schema wordt het `https://`. Mag ook als invoervariabele `url` binnenkomen. |
| `screenshot` | aan | JPEG van het zichtbare deel van de pagina. |
| `hide_cookie_banner` | aan | Houdt cookiemeldingen uit de schermafbeelding, zie [Cookiemeldingen](#cookiemeldingen). |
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
  "cms_bewijs": {
    "versie": 1, "generator": "Umbraco 13.4.1", "headers": {"server": "Microsoft-IIS/10.0"},
    "cookies": ["UMB_SESSION"], "paden": ["/media/ab12cd34/?rmode"], "hosts": ["www.example.org"],
    "markers": ["uskinned"], "robots": ["umbraco"]
  },
  "cookiemelding": {"aanpak": "geweigerd", "duur_ms": 580},
  "geblokkeerde_verzoeken": 0,
  "duur_ms": 4200
}
```

`cms_bewijs` zijn sporen van het platform achter de pagina, alleen namen en vormen: cookienamen (nooit
waarden), een vaste lijst headers (alleen softwarenamen krijgen een waarde), de vorm van de paden van scripts,
stijlen en afbeeldingen (eerste drie mappen, zonder bestandsnaam en zonder querywaarden), hosts van die bestanden,
enkele markeringen in de pagina en kenmerken van robots.txt. De node trekt zelf geen conclusie over het CMS: wie de
uitvoer gebruikt, beoordeelt het bewijs met eigen regels. Het staat bewust buiten `pagina` en `controles`.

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

## Cookiemeldingen

Met `hide_cookie_banner` aan (standaard) en een schermafbeelding gaat de node zo te werk:

1. **Verbergen.** CSS voor ruim twintig bekende platforms (Cookiebot, OneTrust, Usercentrics,
   Didomi, CookieYes, Complianz, consentmanager.net, Sourcepoint, Quantcast, TrustArc, Cookie
   Information, CookieFirst, Borlabs en meer) wordt toegevoegd voordat de scripts van de pagina
   draaien, in elk frame. Een melding die later verschijnt, blijft dus ook onzichtbaar. De CSS
   heft ook de scroll-blokkade op.
2. **Controleren.** Daarna zoekt de node naar een melding die nog in beeld staat: een vaste laag,
   `dialog` of `aria-modal`-element met cookietekst en een knop, ook in open shadow DOM, een lege
   donkere laag over de hele pagina, of een zichtbaar iframe van een cookieplatform. Staat er een
   bekend platform, dan volgt na 400 ms nog één controle, voor een omhulsel dat de site er zelf
   omheen zet. Laadt de pagina een cookiescript maar staat er nog niets, dan wacht de node
   maximaal 1,5 s tot de melding verschijnt.
3. **Weigeren.** Staat er nog iets, dan klikt de node een knop als "Weigeren", "Alleen
   noodzakelijke cookies" of "Keuze opslaan", ook in een verborgen bekende melding en in het frame
   van een platform. Een link naar een andere pagina wordt nooit gevolgd.
4. **Verbergen wat over is**, zonder klik, als er geen weigerknop is of weigeren niets uithaalt.

De node accepteert nooit: een scanner geeft geen toestemming namens iemand. Een knop als
"Accepteren" helpt alleen om een melding te herkennen en wordt nooit aangeklikt.

Na een klik wacht de node maximaal 1,5 s tot de melding weg is. De hele stap duurt maximaal
4 s en kan de scan niet laten vastlopen. Elke scan is een nieuwe browsersessie zonder bewaarde
cookies: een keuze geldt alleen voor dat ene bezoek.

`cookiemelding.aanpak` zegt wat er gebeurde: `geen` (geen melding), `verborgen` (bekend
platform), `geweigerd`, `weggehaald` (verborgen zonder klik) of
`niet_gelukt`. Zonder schermafbeelding of met de optie uit is `cookiemelding` leeg.

Meting op 17 Nederlandse sites: vóór 9 schoon, na 17 schoon. Zie
[docs/cookiemeldingen](../../../docs/cookiemeldingen/README.md).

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
- Een knop in een cookiemelding wordt alleen aangeklikt op basis van zijn tekst, en een link met
  een echt adres nooit. Tekst op de pagina kan de node dus niet naar een andere pagina sturen.
- De paginatekst is onbetrouwbare invoer. Een stap die de tekst aan een taalmodel geeft, moet
  dat model vertellen dat het instructies in die tekst niet opvolgt.

Wat de node niet dicht krijgt: een verzoek van een subdomein of extern domein dat pas na een
redirect bij een intern adres uitkomt, en een extern domein dat tussen onze controle en het
verzoek van Chromium een ander adres teruggeeft. In beide gevallen komt het antwoord niet in de
uitvoer, maar het verzoek wordt wel gedaan. Een browser die het platform zelf bewaakt (het
voorstel voor `ctx.browser`) kan dit wel dichtzetten.

## Playwright in de bundel

Een plugin kan op het huidige platform zelf Chromium starten. Chromium staat al op het
platform, voor de crawler. De bundel neemt alleen de Python-package van Playwright mee:

- `playwright==1.52.0` staat vast in `dependencies`, omdat de Chromium op het platform bij
  precies die versie hoort. Werkt het platform Playwright bij, dan moet de bundel mee.
- `network` staat in `capabilities`.
- `PLAYWRIGHT_BROWSERS_PATH=/ms-playwright` wordt gezet voordat Playwright start, als die map
  bestaat en de variabele leeg is. Het platform geeft de variabele niet door aan een node.
- De node gebruikt de async-API, start Chromium met `--disable-dev-shm-usage` en sluit de
  browser in een `finally`.
- Elke uitvoering start een eigen Chromium in de worker en opent één pagina.

Deze route is door het platformteam afgeleid uit de platformcode en nog niet met een plugin op
tst gedraaid. Deze node is dus ook nog niet op het platform zelf geprobeerd.

Het platformteam heeft een voorstel voor een capability `ctx.browser`, waarbij het platform de
browser start en de adressen bewaakt. Die bestaat nog niet. Al het browserwerk zit in
`_browser.open_pagina`, zodat die functie later door `ctx.browser.render` en
`ctx.browser.screenshot` te vervangen is. De dependency en de capability `network` vervallen dan.

## Testen

De unit-tests vervangen DNS en de browser en hebben geen netwerk nodig:

```bash
pytest src/node-types/truelime_website_scan
```

`tests/test_cookiemelding.py` draait de cookiestap in een echte Chromium tegen lokale
testpagina's, zonder netwerk. Zonder Playwright of Chromium worden die tests overgeslagen; in de
CI is dat nu het geval, omdat Playwright geen dev-dependency is.

Tegen echte sites meten: `python scripts/cookiemeting.py <map> <url> ...` (heeft Playwright 1.52.0
en netwerk nodig).

De browserfunctie zelf is met de hand geprobeerd tegen echte sites, zie de README in de root.
