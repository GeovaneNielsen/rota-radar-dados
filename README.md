# Rota Radar · dados

Lista de radares do Brasil usada pelo app Rota Radar, atualizada todo dia por
um GitHub Action (`gerar.py`).

- `osm`: `[latitude, longitude, limite, tipo]` (tipo 0 = fixo, 1 = semáforo, 2 = trecho), do OpenStreetMap (© colaboradores do OpenStreetMap, licença ODbL).
- `antt`: `[latitude, longitude, limite]`, dos dados abertos da ANTT.
