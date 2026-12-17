# Overdracht: verbeteringen aan de website-scan (branch `wvdt-scan-verbeteringen`)

Voor wie de plugin `truelime_website_scan` kent maar dit werk niet. Stand 17 december 2026. De branch is lokaal, niet gepusht, er is niets getagd en er is geen agent op Limescape aangepast. De plugin op ACC is nu v0.1.0 (tag `v0.1.0`, `4e37d78`).

## In het kort

De branch bevat vijf commits bovenop `main`, in twee delen:

| Deel | Commits | Doel |
|---|---|---|
| Cookiemeldingen en schermafbeelding | `d927f2d`, `2ba5b9e`, `12b5b4c`, `e4f184e` | Een schermafbeelding zonder cookiemelding erover, zonder dat de scanner ooit toestemming geeft |
| CMS-bewijs | `9d2058d`, `cba677d` | Sporen van het platform achter de pagina, zodat de site kan herkennen welk CMS er draait |

Let op: de branch is gemaakt bovenop `cookiemelding-weigeren` (`d927f2d`) en niet bovenop `main`. Een release is een tag op `main`, dus de branch moet eerst naar `main` (zie "Uitbrengen").

## Wat er verandert, per onderdeel

### 1. Cookiemeldingen (`_browser.py`)

Waarom: in de plugin v0.1.0 bleef een melding in beeld staan bij 4 van de 9 geslaagde scans van de campagnesite (umcutrecht, hva, zilverenkruis, rotterdam). De oude code verborg alleen een vaste lijst selectors, vlak voor de opname.

Wat nu gebeurt, in deze volgorde (maximaal 4 seconden, nooit vastlopen, nooit een link volgen):

1. Vóór de pagina-scripts draaien gaat er CSS in die de bekende platforms verbergt (Cookiebot, OneTrust, Usercentrics, Didomi, consentmanager, Sourcepoint, Quantcast, TrustArc, Cookie Information e.a.). Zo verdwijnt ook een melding die pas laat verschijnt.
2. Staat er daarna nog een melding, een donkere laag of een cookieframe in beeld (ook in shadow DOM, ook een eigen `dialog` of `aria-modal`), dan klikt de node op een weigerknop. Herkende teksten zijn onder meer "Weigeren", "Alleen noodzakelijke cookies", "Alle cookies afwijzen" (hva.nl) en "Nee, liever niet" (umcutrecht.nl).
3. Lukt weigeren niet, dan wordt wat over is verborgen, zonder klik.
4. Voor de opname scrolt de node naar de bovenkant (`window.scrollTo(0, 0)`), omdat een klik in een melding de pagina kan verschuiven.

**De regel: de scanner accepteert nooit.** Een scanner geeft geen toestemming namens iemand, en een bezoeker die we voorstellen te laten scannen heeft die toestemming ook niet gegeven. Accepteerknoppen ("Alles accepteren", "Alle cookies toestaan", "Akkoord") worden alleen nog gebruikt om te herkennen dat er een melding staat. Een eerdere versie van de branch (`d927f2d`) klikte als laatste redmiddel wel op accepteren; dat is in `12b5b4c` verwijderd. Gevolg: een melding zonder weigerknop, zoals het keuzescherm van buienradar.nl (alleen "Doorgaan met advertenties" of een abonnement), wordt verborgen en niet meer weggeklikt. Het beeld kan dan deels leeg zijn.

Tests: `tests/test_cookiemelding.py`.

### 2. Optioneel kenmerk in de user-agent (`node.py`, `node-type.yaml`, `i18n`)

Nieuwe invoer `scanner_id`, standaard leeg. Gevuld komt de tekst (alleen afdrukbare ASCII, maximaal 120 tekens, geen regeleinden) achter de eigen user-agent van de browser, bijvoorbeeld `... HeadlessChrome/136 TrueLimeWebsiteScan/0.2 (+https://...)`. De browser blijft zich bekendmaken als headless Chrome; het is een kenmerk, geen vermomming. Het nut: een beheerder die zijn eigen site wil laten scannen kan de scan herkennen en toestaan. Leeg verandert niets aan het bestaande gedrag.

### 3. CMS-bewijs (`_bewijs.py`, `_browser.py`, `node.py`)

Waarom: de site wil kunnen tonen welk CMS een gescande website lijkt te draaien, en de migratiewijzer daarmee vooraf invullen. Tot nu toe kwam alleen de generator-metatag door, en die klopt zelden (in 8 bewaarde scans: 0 goed, 1 fout, namelijk een cachingplugin als CMS). De plugin trekt zelf geen conclusie; de site beoordeelt het bewijs met eigen regels.

Nieuw uitvoerveld `cms_bewijs`, op het hoogste niveau van de uitvoer en bewust niet in `pagina` of `controles` (die twee gaan naar de prompt van de agent):

```json
"cms_bewijs": {
  "versie": 1,
  "generator": "Drupal 11 (https://www.drupal.org)",
  "headers": {"server": "Microsoft-IIS/10.0", "x-drupal-cache": ""},
  "cookies": ["UMB_SESSION", "CurrentContact"],
  "paden": ["/media/ab12cd34/?rmode&width", "/sites/default/files/"],
  "hosts": ["www.example.org"],
  "markers": ["uskinned"],
  "robots": ["umbraco"]
}
```

Alleen namen en vormen, nooit waarden, en alles begrensd:

- **cookies**: namen van cookies na het laden, maximaal 40, nooit een waarde.
- **headers**: een vaste lijst. Alleen softwarenamen (`server`, `x-powered-by`, `x-generator`, `x-aspnet-version`) krijgen een korte waarde; van andere (`x-drupal-cache`, `x-nextjs-cache`, ...) alleen of ze er zijn. Van de `Link`-header alleen of hij naar de WordPress REST-API wijst. `Set-Cookie`, `Authorization` en alles buiten de lijst gaat nooit mee.
- **paden**: de vorm van adressen van scripts, stijlen en afbeeldingen (geen gewone links): de eerste drie mappen, zonder bestandsnaam, GUID's als `{guid}`, de namen van queryparameters zonder waarden, maximaal 60 vormen en maximaal 6 per eerste map (zodat honderden `/media/<id>/`-afbeeldingen de rest niet verdringen).
- **hosts**: hostnamen van die bestanden, maximaal 30.
- **markers**: enkele kenmerken in de pagina (Drupal-instellingen, uSkinned-klassen, Contentful-attributen).
- **robots**: kenmerken van robots.txt (bijvoorbeeld een regel voor `/umbraco`). Alleen gevuld als `checks` aan staat, want robots.txt wordt daar al opgehaald.

Kosten: geen extra verzoeken, geen LLM; één extra `page.evaluate` en `context.cookies()`, naar schatting onder 100 ms (niet gemeten). Tests: `tests/test_bewijs.py` en twee tests in `tests/test_node.py`. Het bewijs wordt in de site gebruikt door `CmsDetector` (zie het verslag `docs/xbyk-migratie/cms-detectie.md` in de repo van de site).

## Gedrag voor bestaande afnemers

| Onderdeel | Verandering | Breekt iets? |
|---|---|---|
| `cookiemelding` (uitvoer) | Nieuw object `{aanpak, duur_ms}`. `aanpak` is `geen`, `verborgen`, `geweigerd` of `weggehaald`. Nooit `geaccepteerd` | Nee, nieuw veld. Wie een eerdere (niet uitgebrachte) branchversie gebruikte en op `geaccepteerd` testte: die waarde bestaat niet meer |
| `cms_bewijs` (uitvoer) | Nieuw veld, ook bij `ok: true` zonder bewijs (dan lege lijsten). Bij een fout ontbreekt het | Nee. Een afnemer die de hele uitvoer als prompt doorgeeft krijgt er extra tekst bij; het advies uit de README blijft alleen `pagina` en `controles` doorgeven |
| `scanner_id` (invoer) | Nieuwe, optionele invoer, standaard leeg | Nee |
| `hide_cookie_banner` | Zelfde invoer, andere werking: naast verbergen ook weigeren | Wel een gedragswijziging: de node kan nu op een weigerknop klikken. Het is geen klik op accepteren of op een link |
| Schermafbeelding | Staat altijd bovenaan de pagina | Nee |
| Doorlooptijd | Geen melding 20 tot 35 ms extra; bekend platform ongeveer 450 ms; weggeklikt 0,6 tot 1,5 s; maximaal 4 s | De hele scan duurde 6 tot 13 s per site, de cookiestap hooguit een achtste |

`controles.cms` en `controles.cms_versie` (uit de generator-metatag) zijn ongewijzigd. De site gebruikt ze niet meer als bewijs op zichzelf.

## Hoe het is getest

- **Unit- en node-tests**: 56 geslaagd, 1 overgeslagen (`pytest`, Python 3.13 lokaal; de CI gebruikt 3.12). `ruff check src` schoon. `limescape-plugin validate` is bij de cookiewerkzaamheden geslaagd; na de CMS-wijziging niet opnieuw gedraaid, dus doe dat vóór de tag.
- **Cookiemeldingen, lokale meting** met Playwright 1.52.0 (die van de plugin) op Windows, venster 1280 × 800, met `scripts/cookiemeting.py`. Eerste meting op 17 sites: 9 schoon vóór, 17 schoon ná. Herhaald met de regel "nooit accepteren" op 20 sites (de 16 van de eerste meting plus umcutrecht, hva, zilverenkruis en rotterdam): 8 geweigerd, 8 verborgen (bekend platform), 1 verborgen zonder klik (buienradar), 3 zonder melding, nergens geaccepteerd. Alle beelden met het oog bekeken: 18 schoon, 2 met een schoonheidsfout (zie "Open keuzes"). De uitkomst en de voor- en nabeelden staan in `docs/cookiemeldingen`.
- **Kenmerk in de user-agent**, lokaal op 12 sites: geen verschil. Werkende sites bleven werken, de vier die de scanner weigeren (deltion, amsterdam, ah, denhaag) bleven weigeren.
- **CMS-bewijs, proef** op 40 sites (8 bewaarde scanresultaten, controle- en vergelijkingssites, 10 klantcases en 16 nieuwe doelgroepsites), twee gewone verzoeken per site (homepage en robots.txt). Het bewijs is daarna met dezelfde vormgeving als de plugin nagemaakt uit de opgenomen antwoorden en door de regelset van de site gehaald: 15 getoond (14 goed, 1 botst met een casebeschrijving), 0 fout, 25 terecht niets. De regels zijn met deze sites voor ogen geschreven; dat is geen onafhankelijke toets. Uitwerking in `docs/xbyk-migratie/cms-detectie.md` in de siterepo.

**Niet gedaan, eerlijk:**

- Niet in een echte browser binnen Limescape, en niet in de bundel voor Linux. Het is lokaal getest op Windows.
- Niet met de echte agent `wvdt_url_scan` en geen echte scan via Limescape (elke scan kost geld).
- De JavaScript van `LEES_BEWIJS` in `_browser.py` is alleen op syntaxis gecontroleerd (`node --check`) en via de Python-kant getest. Dat de browser er echt de verwachte lijsten mee teruggeeft, is niet in een echte pagina bekeken. De opgenomen proef gebruikt statische HTML, een echte browser ziet iets meer (scripts, cookies na het laden).
- De CI in GitHub Actions en `limescape-plugin validate` na de laatste wijziging zijn niet gedraaid.
- De sites zijn gemeten vanaf een laptop. Vanaf een datacenteradres weigeren waarschijnlijk meer sites.

## Controle na de release op ACC

Hooguit vijf scans, daarna `outputData.site` van de run bekijken:

1. **umcutrecht.nl**, **hva.nl** en **zilverenkruis.nl**: geen cookiemelding meer in beeld, de kop van de homepage zichtbaar. `site.cookiemelding.aanpak` is `geweigerd`.
2. **truelime.nl**: blijft een goed beeld. Daar is ook de CMS-regel te controleren: truelime.nl is Umbraco.
3. **Een site die de scanner weigert** (bijvoorbeeld deltion.nl): blijft een weigering. De site toont dan zijn eigen melding "laat geen automatische bezoekers toe".
4. **Komt `site.cms_bewijs` door in `outputData.site` van de agent?** Zo niet, dan moet de agentversie worden aangepast zodat de uitvoer van de node als geheel in `site` blijft. Zonder dat toont de site gewoon minder vaak een CMS (alleen via de generator, zoals nu); er breekt niets.
5. **Wat de site dan laat zien**: onder de trede "nu" een regel "Deze website lijkt op X te draaien" met twee links, alleen bij hoge zekerheid en voor Umbraco, Kentico, Drupal, Sitecore, Optimizely en AEM. Bij twijfel niets. Voor truelime.nl moet dat Umbraco zijn; staat er niets, kijk dan of `cms_bewijs` gevuld is (cookies, paden, robots).

## Open keuzes

- **Kenmerk in de user-agent: aan of uit?** Standaard staat het uit. Aanzetten kan met `scanner_id` in de agent (bijvoorbeeld `TrueLimeWebsiteScan/0.2 (+https://dewebsitevandetoekomst.nl/scanner)`). Daar hoort dan een pagina bij die uitlegt wie de scanner is en wat hij doet; die pagina bestaat nog niet. Zonder die pagina niet aanzetten: een kenmerk dat naar niets verwijst helpt een beheerder niet.
- **action.com**: na het weigeren staat een landkeuze in beeld. Dat is geen cookiemelding en valt buiten deze stap; het beeld klopt verder.
- **buienradar.nl**: na het verbergen van het keuzescherm van DPG (zonder klik, volgens de regel) is het bovenste deel van het beeld wit. Dat is het gevolg van "nooit accepteren"; er is geen weigerknop.
- Of de gescande website een uitleg of toestemming nodig heeft om het kenmerk te accepteren, is niet onderzocht.

## Uitbrengen, zoals de repo dat doet (nog niet uitgevoerd)

Een release is een tag `vX.Y.Z` op `main`. De workflow `release` (`.github/workflows/release.yml`) draait eerst de CI (`validate`, bundel bouwen, `pytest`, `ruff`), bouwt dan de bundel en maakt een GitHub-release met de activatie-hash in de notities. Een Limescape-beheerder activeert die release op de omgeving; wie code bijdraagt activeert niet zelf. De enige bestaande tag is `v0.1.0`. Omdat de branch nieuw gedrag en nieuwe velden brengt, ligt `v0.2.0` voor de hand (de siterepo verwijst al naar "vanaf v0.2.0" voor het veld `cookiemelding`).

1. Controleer lokaal: `uv sync`, `uv run limescape-plugin validate`, `uv run pytest`, `uv run ruff check .`
2. Zet de branch via een pull request in `main` (de branch bevat ook `d927f2d` en alles daarvoor dat nog niet in `main` zit). Laat de CI slagen.
3. Tag op `main`: `git tag v0.2.0` en `git push origin v0.2.0`. De tagpush start de release.
4. Controleer de release op GitHub: de bundel en `SHA256SUMS`, en de activatie-hash in de notities.
5. Een Limescape-beheerder activeert de nieuwe versie op ACC (daar is de plugin nu v0.1.0).
6. De agent `wvdt_url_scan` gebruikt de plugin via de node `truelime_website_scan`. Zet de agent op de nieuwe pluginversie (dat is een agentwijziging, die buiten deze branch valt) en vul `scanner_id` alleen als de open keuze hierboven is beslist.
7. Doe de controle uit de vorige sectie.

### Terugdraaien

- Het snelste: de agent weer op de vorige pluginversie (v0.1.0) zetten. De site werkt zonder `cookiemelding` en `cms_bewijs` (hij toont dan minder, er breekt niets) en de oude melding in beeld komt terug.
- Een slechte release kan een beheerder deactiveren; de tag zelf laat je staan. Herstel gaat met een nieuwe tag `v0.2.1` met een rechtzettende wijziging, niet door een tag te verplaatsen.
- Alleen het kenmerk in de user-agent terugdraaien: `scanner_id` leeg laten.
- Alleen het gedrag bij cookiemeldingen terugdraaien kan zonder code: `hide_cookie_banner` uit. Dan blijft er geen melding verborgen en wordt er niets geweigerd; de melding staat in beeld.

## Waar je kijkt

| Wat | Waar |
|---|---|
| Cookielogica | `src/node-types/truelime_website_scan/_browser.py` (`ruim_cookiemelding_op`, `BEKENDE_MELDINGEN`, de lijsten weiger- en accepteerteksten) |
| Kenmerk in de user-agent | `node.py` (`_kenmerk`), `node-type.yaml`, `i18n/` |
| CMS-bewijs | `_bewijs.py`, `LEES_BEWIJS` in `_browser.py`, `node.py` (`cms_bewijs`) |
| Uitvoer en invoer in woorden | `src/node-types/truelime_website_scan/README.md` |
| Meting cookiemeldingen | `docs/cookiemeldingen/README.md`, `scripts/cookiemeting.py` |
| Onderzoek en gebruik aan de siteskant | siterepo: `docs/xbyk-migratie/scan-mislukkingen.md`, `docs/xbyk-migratie/cms-detectie.md`, `docs/website-scan.md` |
