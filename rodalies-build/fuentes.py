# Fuentes de datos compartidas por stats.py (fotos cada 15 min) y tramos.py (lecturas cada minuto) · MonkiSoft
import json, urllib.request


def get(u, timeout=25):
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


# Renfe directo; si no responde (a veces bloquea a GitHub), a través de nuestro puente; si tampoco, vacío
def renfe(p, timeout=25):
    for u in ('https://gtfsrt.renfe.com/' + p, 'https://rodalies.erathegameoftime.com/' + p, 'https://rodalies.jhmuyo.workers.dev/' + p):
        try:
            d = get(u, timeout)
            if isinstance(d, dict) and 'entity' in d:
                return d
        except Exception as e:
            print('sin respuesta', u, e)
    return {}
