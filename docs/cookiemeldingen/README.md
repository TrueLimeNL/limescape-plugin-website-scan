# Cookiemeldingen in de schermafbeelding

Meting van 11 december 2026, lokaal op Windows met Playwright 1.52.0 en de Chromium die daarbij
hoort, venster 1280 × 800. Vóór is `main` (v0.1.0), na is de branch `cookiemelding-weigeren`.
De beelden zelf: [voor.jpg](voor.jpg) en [na.jpg](na.jpg).

## Waarom meldingen bleven staan

De node verborg meldingen met één CSS-regel voor een vaste lijst selectors, die pas vlak voor de
schermafbeelding werd toegevoegd. Dat miste:

- eigen meldingen zonder bekende naam (ANWB, KvK, Omroep Brabant, MediaMarkt, Buienradar);
- meldingen in shadow DOM (IKEA, consentmanager.net bij Praxis), waar CSS van de pagina niet komt;
- een eigen omhulsel of donkere achtergrond van de site rond een bekend platform (Action om
  Cookiebot heen): de melding was weg, de grijze laag bleef;
- meldingen die pas na de controle verschijnen.

## Testsites

Gekozen op spreiding in platforms. Ruim dertig andere kandidaten vielen af omdat ze een headless
browser blokkeren (onder meer bol.com, Coolblue, Rabobank, Telegraaf, Zalando, AH, ING,
Decathlon, Thuisbezorgd): daar is geen cookiemelding te zien maar een blokkadepagina.

| Site | Platform | Vóór | Na | Aanpak na | Tijd cookiestap |
| --- | --- | --- | --- | --- | --- |
| iknl.nl | geen melding gezien | schoon | schoon | geen | 32 ms |
| nos.nl | geen melding gezien | schoon | schoon | geen | 34 ms |
| zgt.nl | Cookiebot | schoon | schoon | verborgen | 469 ms |
| action.com | Cookiebot in eigen omhulsel | grijze laag | schoon | geweigerd | 1355 ms |
| vodafone.nl | OneTrust | schoon | schoon | verborgen | 456 ms |
| ikea.com | eigen, in shadow DOM | melding | schoon | geweigerd | 863 ms |
| hema.nl | Usercentrics | schoon | schoon | geen | 33 ms |
| cookieyes.com | CookieYes | schoon | schoon | verborgen | 463 ms |
| complianz.io | Complianz | schoon | schoon | verborgen | 446 ms |
| nrc.nl | Didomi | schoon | schoon | verborgen | 623 ms |
| marktplaats.nl | Sourcepoint | schoon | schoon | geen | 28 ms |
| praxis.nl | consentmanager.net (shadow DOM) | melding | schoon | verborgen | 456 ms |
| kvk.nl | eigen (`dialog`) | melding | schoon | geweigerd | 1281 ms |
| anwb.nl | eigen | melding | schoon | geweigerd | 574 ms |
| omroepbrabant.nl | eigen (`dialog`) | melding | schoon | geweigerd | 1464 ms |
| mediamarkt.nl | eigen | melding | schoon | geweigerd ("Opslaan" met alleen noodzakelijk) | 1492 ms |
| buienradar.nl | DPG-keuzescherm (betalen of advertenties) | melding | schoon | geaccepteerd of geen, zie onder | 21 tot 2159 ms |

**Vóór: 9 van 17 schoon. Na: 17 van 17 schoon.**

- Buienradar toont niet bij elk bezoek een keuzescherm. Als het er staat, is er geen knop om te
  weigeren: alleen "Doorgaan" (gratis met advertenties) of een abonnement. De node klikt dan
  "Doorgaan", en dat telt als accepteren. Zonder keuzescherm is de aanpak `geen`.
- "Geen" bij HEMA en Marktplaats betekent dat er bij die meting geen zichtbare melding was.
- Sourcepoint (Marktplaats) toont de melding in een iframe. De container staat in de lijst met
  bekende platforms. Als die toch zichtbaar blijft, wordt de knop in het frame zelf gezocht.

## Doorlooptijd

De oude code wachtte altijd 200 ms na het verbergen. Nu:

- geen melding: 20 tot 35 ms (sneller dan voorheen);
- bekend platform verborgen: ongeveer 450 ms, waarvan 400 ms een nacontrole op een omhulsel of
  achtergrond van de site zelf;
- melding weggeklikt: 0,6 tot 1,5 s;
- maximaal 4 s, daarna wordt wat er nog staat verborgen. De pagina loopt nooit vast op een
  melding die niet gevonden wordt.

De hele scan duurde in deze meting 6 tot 13 s per site; de cookiestap is daarvan hooguit een
achtste.

## Herziening 17 december 2026: nooit accepteren

Branch `wvdt-scan-verbeteringen`. De node accepteert niet meer: een scanner geeft geen toestemming
namens iemand. Volgorde nu: bekende platforms verbergen, dan weigeren, en lukt dat niet, verbergen
zonder klik (`weggehaald`). Nieuwe weigerknoppen: "Alle cookies afwijzen" (hva.nl) en "Nee, liever
niet" (umcutrecht.nl); "Alle cookies toestaan" telt mee om een melding te herkennen. Voor de
schermafbeelding scrolt de node naar boven.

Meting op de 16 sites hierboven plus umcutrecht.nl, hva.nl, zilverenkruis.nl en rotterdam.nl:

| Aanpak | Sites |
|---|---|
| geweigerd | action.com, kvk.nl, anwb.nl, omroepbrabant.nl, mediamarkt.nl, umcutrecht.nl, hva.nl, zilverenkruis.nl, rotterdam.nl |
| verborgen (bekend platform) | zgt.nl, vodafone.nl, ikea.com, hema.nl, cookieyes.com, nrc.nl, praxis.nl |
| weggehaald (zonder klik) | buienradar.nl |
| geen melding | iknl.nl, nos.nl, marktplaats.nl |

Alle beelden bekeken. Schoon, op twee na: bij action.com staat na het weigeren een landkeuze in
beeld (geen cookiemelding), en bij buienradar.nl is na het verbergen van de keuzemuur van DPG het
bovenste deel van het beeld wit. Vroeger werd die muur weggeklikt met accepteren; dat doen we bewust
niet meer.
