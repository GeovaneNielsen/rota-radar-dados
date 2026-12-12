"""Baixa todos os radares do Brasil (OpenStreetMap + ANTT) e grava radares.json."""
import csv, io, json, math, sys, time, urllib.parse, urllib.request

UA = {"User-Agent": "rota-radar-dados/1.0 (uso pessoal; GitHub Actions)"}
Q = ('[out:json][timeout:900];area["ISO3166-1"="BR"][admin_level=2]->.br;('
     'node["highway"="speed_camera"](area.br);node["enforcement"](area.br);'
     'relation["type"="enforcement"](area.br););out center tags;')
SERVIDORES = [
    ("https://overpass-api.de/api/interpreter", "POST"),
    ("https://overpass.private.coffee/api/interpreter", "POST"),
    ("https://maps.mail.ru/osm/tools/overpass/api/interpreter", "GET"),
]
ENF = {"maxspeed", "traffic_signals", "average_speed", "section"}


def baixar(url, data=None, timeout=900):
    req = urllib.request.Request(url, data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def osm():
    corpo = urllib.parse.urlencode({"data": Q})
    for url, metodo in SERVIDORES:
        for tentativa in range(2):
            try:
                raw = baixar(url, corpo.encode()) if metodo == "POST" else baixar(url + "?" + corpo)
                j = json.loads(raw)
                el = j.get("elements") or []
                if len(el) > 1000:
                    print(f"OSM: {len(el)} elementos de {url}")
                    return el
                print(f"{url}: resposta curta ({len(el)}) {j.get('remark','')}", file=sys.stderr)
            except Exception as e:
                print(f"{url} falhou: {e}", file=sys.stderr)
            time.sleep(20)
    return None


def tipo(t):
    enf, sc = t.get("enforcement", ""), t.get("speed_camera", "")
    if enf == "traffic_signals" or sc == "traffic_signals":
        return 1
    if enf in ("average_speed", "section") or sc == "average_speed":
        return 2
    return 0


def parse_osm(el):
    out = []
    for e in el:
        t = e.get("tags") or {}
        lat = e.get("lat", (e.get("center") or {}).get("lat"))
        lon = e.get("lon", (e.get("center") or {}).get("lon"))
        if lat is None:
            continue
        enf = t.get("enforcement", "")
        if e["type"] == "node" and t.get("highway") != "speed_camera" and enf not in ENF:
            continue
        if e["type"] == "relation" and enf and enf not in ENF:
            continue
        try:
            lim = int("".join(ch for ch in t.get("maxspeed", "") if ch.isdigit())[:3] or 0)
        except ValueError:
            lim = 0
        out.append([round(lat, 5), round(lon, 5), lim, tipo(t)])
    return dedup(out)


def dedup(lst, raio=25):
    grade, final = {}, []
    for r in lst:
        ci, cj = round(r[0] * 500), round(r[1] * 500)
        dup = None
        for a in (-1, 0, 1):
            for b in (-1, 0, 1):
                for o in grade.get((ci + a, cj + b), []):
                    dy = (o[0] - r[0]) * 111320
                    dx = (o[1] - r[1]) * 111320 * math.cos(math.radians(r[0]))
                    if math.hypot(dx, dy) < raio:
                        dup = o
        if dup:
            if not dup[2] and r[2]:
                dup[2] = r[2]
            if dup[3] == 0 and r[3]:
                dup[3] = r[3]
            continue
        final.append(r)
        grade.setdefault((ci, cj), []).append(r)
    return final


def antt():
    try:
        pkg = json.loads(baixar("https://dados.antt.gov.br/api/3/action/package_show?id=radar", timeout=120))
        res = next(x for x in pkg["result"]["resources"] if "csv" in (x.get("format") or "").lower())
        raw = baixar(res["url"], timeout=300)
        try:
            txt = raw.decode("utf-8")
        except UnicodeDecodeError:
            txt = raw.decode("latin-1")
        rows = csv.DictReader(io.StringIO(txt.lstrip("﻿")), delimiter=";")
        out = []
        for r in rows:
            r = {(k or "").strip().lower(): (v or "") for k, v in r.items()}
            if "inativ" in r.get("situacao", "").lower():
                continue
            try:
                lat = float(r["latitude"].replace(",", "."))
                lon = float(r["longitude"].replace(",", "."))
            except (KeyError, ValueError):
                continue
            if not lat or lat > 6 or lat < -34:
                continue
            lim = int(r["velocidade_leve"]) if r.get("velocidade_leve", "").isdigit() else 0
            out.append([round(lat, 5), round(lon, 5), lim])
        print(f"ANTT: {len(out)} radares")
        return out or None
    except Exception as e:
        print(f"ANTT falhou: {e}", file=sys.stderr)
        return None


QA = ('[out:json][timeout:900];area["ISO3166-1"="BR"][admin_level=2]->.br;('
      'node["traffic_calming"~"^(bump|hump|table|cushion|yes)$"](area.br);'
      'node["barrier"="toll_booth"](area.br);way["barrier"="toll_booth"](area.br););out center tags;')
LOMB = {"bump", "hump", "table", "cushion", "yes"}


def avisos():
    corpo = urllib.parse.urlencode({"data": QA})
    for url, metodo in SERVIDORES:
        for tentativa in range(2):
            try:
                raw = baixar(url, corpo.encode()) if metodo == "POST" else baixar(url + "?" + corpo)
                el = json.loads(raw).get("elements") or []
                if len(el) > 1000:
                    lomb, ped = [], []
                    for e in el:
                        t = e.get("tags") or {}
                        lat = e.get("lat", (e.get("center") or {}).get("lat"))
                        lon = e.get("lon", (e.get("center") or {}).get("lon"))
                        if lat is None:
                            continue
                        if t.get("barrier") == "toll_booth":
                            ped.append([round(lat, 5), round(lon, 5), (t.get("name") or "")[:40]])
                        elif t.get("traffic_calming") in LOMB:
                            lomb.append([round(lat, 5), round(lon, 5)])
                    print(f"Avisos: {len(lomb)} lombadas, {len(ped)} pedágios de {url}")
                    return {"ts": int(time.time() * 1000), "lomb": lomb, "ped": ped}
            except Exception as e:
                print(f"avisos {url} falhou: {e}", file=sys.stderr)
            time.sleep(20)
    return None


def main():
    try:
        antigo = json.load(open("radares.json"))
    except Exception:
        antigo = {}
    el = osm()
    lista_osm = parse_osm(el) if el else antigo.get("osm")
    lista_antt = antt() or antigo.get("antt") or []
    if not lista_osm:
        sys.exit("Sem dados do OpenStreetMap e nenhum arquivo anterior.")
    dados = {"ts": int(time.time() * 1000), "osm": lista_osm, "antt": lista_antt}
    if el is None and antigo:
        dados["ts"] = antigo.get("ts", dados["ts"])
    json.dump(dados, open("radares.json", "w"), separators=(",", ":"))
    print(f"radares.json: {len(lista_osm)} OSM + {len(lista_antt)} ANTT")
    a = avisos()
    if a:
        json.dump(a, open("avisos.json", "w"), separators=(",", ":"))


if __name__ == "__main__":
    main()
