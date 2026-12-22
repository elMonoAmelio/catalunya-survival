# Vigía de las fuentes de datos (MonkiSoft): cada hora compara lo que publican Renfe y Rodalies con lo habitual y avisa de los cambios.
# Nació el 22/12/2026: Renfe quitó el campo del retraso el 18/12 y tardamos cuatro días en enterarnos.
#   vigia.py ESTADO.json  →  actualiza el estado y escribe avisos.json: [{"clave", "titulo", "texto"}] y resueltos.json: [clave]
import json, sys, time, datetime, zoneinfo
from fuentes import get

TZ = zoneinfo.ZoneInfo('Europe/Madrid')
RENFE = 'https://gtfsrt.renfe.com/'
RODALIES = 'https://serveisgrs.rodalies.gencat.cat/api/'
PUENTE = 'https://rodalies.jhmuyo.workers.dev/estado.json'
RAMA = 'https://raw.githubusercontent.com/elMonoAmelio/catalunya-survival/'
MIN = 20          # con menos trenes (madrugada) no se compara nada
SEGUIDAS = 2      # pasadas seguidas con el mismo cambio antes de avisar: un fallo suelto no molesta
CAIDAS = 4        # si lo que pasa es que no responde, más: a veces solo no contesta a GitHub
VALORES = ('currentStatus', 'scheduleRelationship')   # campos con valores fijos: un valor nuevo también es un cambio


def campos(o, ruta=''):
    """Rutas de todos los campos de un registro; en los de valores fijos, también el valor."""
    if isinstance(o, dict):
        for k, v in o.items():
            r = ruta + '.' + k if ruta else k
            yield r
            if k in VALORES: yield r + '=' + str(v)
            yield from campos(v, r)
    elif isinstance(o, list):
        for v in o: yield from campos(v, ruta + '[]')


def parte(regs):
    """Qué parte de los registros lleva cada campo (0 a 1)."""
    n = {}
    for r in regs:
        for c in set(campos(r)): n[c] = n.get(c, 0) + 1
    return {c: k / len(regs) for c, k in n.items()}


def compara(nombre, antes, ahora):
    """Campos que casi todos llevaban y ya casi nadie lleva, y campos nunca vistos."""
    out = {}
    for c, p in antes.items():
        if p >= .8 and ahora.get(c, 0) < .1:
            out[f'{nombre}|falta|{c}'] = (f'{nombre}: ha desaparecido «{c}»', f'Lo llevaban el {p:.0%} de los registros y ahora el {ahora.get(c, 0):.0%}.')
    for c, p in ahora.items():
        if c not in antes and (p >= .2 or '=' in c):
            out[f'{nombre}|nuevo|{c}'] = (f'{nombre}: aparece «{c}»', f'No se había visto nunca y ahora lo lleva el {p:.0%} de los registros.')
    return out


def lee():
    """Registros de cada fuente; las que no responden, en fallos."""
    F, mal = {}, {}

    def pide(nombre, url, saca):
        for _ in range(3):
            try:
                F[nombre] = saca(get(url, 40)); mal.pop(nombre, None); return
            except Exception as e:
                mal[nombre] = f'{type(e).__name__}: {e}'[:200]; time.sleep(5)
    rod = lambda d, k: [e for e in d['entity'] if ((e.get(k) or {}).get('trip') or {}).get('tripId', '').startswith('51')]
    pide('Renfe retrasos', RENFE + 'trip_updates.json', lambda d: rod(d, 'tripUpdate'))
    pide('Renfe posiciones', RENFE + 'vehicle_positions.json', lambda d: rod(d, 'vehicle'))
    pide('Renfe avisos', RENFE + 'alerts.json', lambda d: d['entity'])
    pide('Rodalies salidas', RODALIES + 'departures?lang=es&fullResponse=true&stationId=79009', lambda d: d['trains'])
    pide('Rodalies avisos', RODALIES + 'notices?limit=500&sort=date,desc&sort=time,desc', lambda d: d['included'])
    return F, mal


def propio(ahora):
    """Lo nuestro: horario del día, fotos de las estadísticas y puente de Cloudflare. Devuelve problemas, líneas y estaciones."""
    out, red, ymd = {}, None, ahora.strftime('%Y%m%d')
    try:
        P = get(RAMA + 'horarios/rod_pack.json')
        hoy = P['days'].index(ymd) if ymd in P['days'] else None
        if hoy is None: out['horario'] = ('El horario no incluye el día de hoy', f'Días que tiene: {", ".join(P["days"])}.')
        red = {'líneas': sorted({r[0] for r in P['routes']}), 'estaciones': sorted({s[3] for s in P['stops']})}
        tids = {P['tids'][i] for i, t in enumerate(P['trips']) if hoy is not None and t[0] in (hoy, hoy - 1)}
    except Exception as e:
        out['horario'] = ('No se puede leer el horario', str(e)[:200]); tids = set()
    try:
        H = get(RAMA + 'stats/hoy.json')
        viejo = (ahora - datetime.datetime.fromisoformat(H['upd'])).total_seconds() / 60
        if viejo > 90: out['fotos'] = ('Las estadísticas se han parado', f'La última foto es de hace {viejo:.0f} min.')
        ult = H['snaps'][-3:]
        if len(ult) == 3 and all(not s['n'] and s.get('nd', 0) >= MIN for s in ult):
            out['retrasos'] = ('Ningún tren lleva retraso conocido', 'Renfe sitúa los trenes, pero no se puede saber el retraso de ninguno en las 3 últimas fotos. Pasó el 18/12/2026.')
    except Exception as e:
        out['fotos'] = ('No se pueden leer las estadísticas', str(e)[:200])
    try:
        e = get(PUENTE)['est']
        viejo = ahora.timestamp() / 60 - e['at'] / 6e4
        if viejo > 15: out['puente'] = ('El puente de Cloudflare no actualiza el estado de las líneas', f'El último cálculo es de hace {viejo:.0f} min. Puede haber pasado el límite de CPU del plan gratuito: mirar rodalies › Métricas.')
    except Exception as e:
        out['puente'] = ('El puente de Cloudflare no responde', f'{type(e).__name__}: {e}'[:200])
    return out, red, tids


def revisa(E, F, mal, prop, red, tids):
    """Compara con el estado E (lo cambia) y devuelve (avisos, claves resueltas)."""
    base, vis, av = E.setdefault('base', {}), {}, E.setdefault('avisados', {})
    for n, e in mal.items(): vis['caida|' + n] = (f'{n}: no responde', e)
    for n, regs in F.items():
        if len(regs) < (MIN if n.startswith('Renfe') and n != 'Renfe avisos' else 5): continue
        p = parte(regs)
        if n in base: vis.update(compara(n, base[n], p))
        else: base[n] = p
    vp = [e['vehicle']['trip']['tripId'] for e in F.get('Renfe posiciones', [])]
    if len(vp) >= MIN and tids:
        fuera = [t for t in vp if t not in tids]
        if len(fuera) / len(vp) > .2: vis['trenes'] = ('Muchos trenes de Renfe no están en el horario', f'{len(fuera)} de {len(vp)}. Por ejemplo: {", ".join(fuera[:5])}.')
    vis.update({'propio|' + k: v for k, v in prop.items()})
    for k, v in (red or {}).items():
        a = E.setdefault('red', {}).setdefault(k, v)
        for x in sorted(set(v) - set(a)): vis[f'red|nuevo|{x}'] = (f'Renfe añade en {k}: {x}', 'No estaba en los horarios anteriores.')
        for x in sorted(set(a) - set(v)): vis[f'red|falta|{x}'] = (f'Renfe quita de {k}: {x}', 'Estaba en los horarios anteriores y ya no sale en los próximos 9 días.')
    # solo se avisa de lo que se repite; una vez por cambio
    seg = {c: E.get('seguidas', {}).get(c, 0) + 1 for c in vis}
    nuevos = [dict(clave=c, titulo=vis[c][0], texto=vis[c][1]) for c, k in seg.items() if k >= (CAIDAS if c.startswith('caida|') else SEGUIDAS) and c not in av]
    # resuelto: ya no se ve y su fuente sí se ha podido mirar
    mirado = lambda c: c.split('|')[0] not in mal and (c.split('|')[0] not in base or c.split('|')[0] in F and len(F[c.split('|')[0]]) >= 5)
    res = [c for c in av if c not in vis and mirado(c)]
    for a in nuevos: av[a['clave']] = a['titulo']
    for c in res: del av[c]
    E['seguidas'] = seg
    # campos raros vistos por primera vez en pocos registros: se apuntan sin avisar, para no avisar más tarde como si fueran nuevos
    for n, regs in F.items():
        if n in base:
            for c in parte(regs):
                if c not in base[n] and f'{n}|nuevo|{c}' not in vis: base[n][c] = 0
    return nuevos, res


if __name__ == '__main__':
    ruta = sys.argv[1]
    try:
        with open(ruta) as f: E = json.load(f)
    except FileNotFoundError:
        E = {}   # primera vez: solo se apunta lo que hay
    ahora = datetime.datetime.now(TZ)
    F, mal = lee()
    prop, red, tids = propio(ahora)
    nuevos, res = revisa(E, F, mal, prop, red, tids)
    E['visto'] = ahora.isoformat(timespec='minutes')
    for n, o in ((ruta, E), ('avisos.json', nuevos), ('resueltos.json', res)):
        with open(n, 'w') as f: json.dump(o, f, ensure_ascii=False, indent=1)
    print('puente:', prop.get('puente', 'bien'))
    print({n: len(r) for n, r in F.items()}, 'sin respuesta:', mal, 'propio:', prop)
    print('en observación:', E['seguidas'], 'avisos:', [a['titulo'] for a in nuevos], 'resueltos:', res)
