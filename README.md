# limescape-plugin-website-scan

Eigen node types van TrueLime voor het Limescape AI Platform. De codes beginnen met `truelime_`.

Zet in deze repo nooit klantdata, echte identifiers, sleutels of tokens.

## Node types

| Code | Wat het doet |
| --- | --- |
| [`truelime_website_scan`](src/node-types/truelime_website_scan/README.md) | Opent een publieke webpagina in Chromium en geeft inhoud, schermafbeelding en controles terug. |

## Opbouw

Elke node staat in `src/node-types/<code>/` met een manifest (`node-type.yaml`), de code
(`node.py` en hulpmodules met een underscore), vertalingen in `i18n/nl.json` en `i18n/en.json`,
een icoon, een README en tests. De opzet, de CI en de release volgen
[limescape-plugins](https://github.com/tl-yourivandersande/limescape-plugins).

## Ontwikkelen

Python 3.12 en [uv](https://docs.astral.sh/uv/):

```bash
uv sync
uv run limescape-plugin validate
uv run pytest
uv run ruff check .
```

## Release en activatie

Een release is een tag `vX.Y.Z` op `main`. De workflow `release` bouwt de bundel en zet hem
met de activatie-hash bij de GitHub-release. Een Limescape-beheerder registreert deze repo als
bron voor het team en activeert elke release. Wie code bijdraagt, activeert niet zelf.

## Status

Nog niet gereleased en nog niet geactiveerd op een Limescape-omgeving.

Wat wel is gedaan, lokaal op Windows met Python 3.13 en SDK 1.64.7: de unit-tests,
`limescape-plugin validate`, `ruff`, en een proef van de browserfunctie tegen echte sites met
Playwright 1.52.0. Niet gedaan: de CI in GitHub Actions, de bouw van de bundel voor Linux en
een run op het platform zelf.
