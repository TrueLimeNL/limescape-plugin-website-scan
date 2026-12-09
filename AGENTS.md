# Instructies voor coding agents

Deze repo bevat dynamische node types voor het Limescape AI Platform.

- Lees eerst `README.md` en de README van de node die je aanpast.
- Node types staan in `src/node-types/<code>/`; de code begint met `truelime_`.
- Gebruik alleen de standaardbibliotheek, `limescape_plugin_sdk`, de dependencies uit het manifest en
  relatieve hulpmodules.
- Houd nodes stateless. Bewaar geen credentials of invoer in globale variabelen.
- Log of retourneer geen geheimen en geen ruwe foutmeldingen van externe diensten.
- Begrens elke externe aanroep met een time-out en een maximale omvang.
- Declareer elke capability en elke dependency in `node-type.yaml`.
- Draai `limescape-plugin validate`, `pytest` en `ruff check .` en noem in je overdracht welke je
  echt hebt gedraaid en wat nog nodig is voor activatie.
