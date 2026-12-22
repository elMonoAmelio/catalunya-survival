# Vigía de las fuentes de datos (MonkiSoft): cada hora compara lo que publican Renfe y Rodalies con lo habitual y avisa de los cambios.
# Nació el 22/12/2026: Renfe quitó el campo del retraso el 18/12 y tardamos cuatro días en enterarnos.
#   vigia.py ESTADO.json  →  actualiza el estado y escribe avisos.json: [{"clave", "titulo", "texto"}] y resueltos.json: [clave]
import json, statistics, sys, time, datetime, zoneinfo
from fuentes import get

TZ = zoneinfo.ZoneInfo('Europe/Madrid')
RENFE = 'https://gtfsrt.renfe.com/'
RODALIES = 'https://serveisgrs.rodalies.gencat.cat/api/'
PUENTE = 'https://rodalies.jhmuyo.workers.dev/estado.json'
RAMA = 'https://raw.githubusercontent.com/elMonoAmelio/catalunya-survival/'
MIN = 20           # con menos trenes (madrugada) no se compara nada
MIN_REG = {'Rodalies salidas': 10, 'Rodalies avisos': 5}   # registros necesarios para comparar; las demás fuentes, MIN
SEGUIDAS = 2       # horas seguidas con el mismo cambio antes de avisar: un fallo suelto no molesta
CAIDAS = 4         # si lo que pasa es que no responde, más: a veces solo no contesta a GitHub
DIAS_NUEVO, DIAS_FALTA = 7, 30   # a los días que un cambio se da por habitual y su aviso se cierra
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


def compara(nombre, base, regs, avisados):
    """Campos que faltan y campos nuevos respecto a lo habitual (base: campo → parte de los registros que lo lleva)."""
    ahora, out = parte(regs), {}
    for c, p in base.items():
        if p < .3 or p * len(regs) < 5: continue
        a, k = ahora.get(c, 0), f'{nombre}|falta|{c}'
        # avisado ya: sigue faltando hasta que vuelve casi del todo
        if a < p / 4 or p >= .95 and a < .6 or k in avisados and a < .8 * p:
            out[k] = (f'{nombre}: falta «{c}»', f'Lo llevaban el {p:.0%} de los registros y ahora el {a:.0%}.')
    for c, a in ahora.items():
        b = base.get(c)
        if b is None and ('=' in c or a >= .2 and a * len(regs) >= 3) or b is not None and b < .2 and a >= .8:
            out[f'{nombre}|nuevo|{c}'] = (f'{nombre}: aparece «{c}»', f'Lo llevaban el {b or 0:.0%} de los registros y ahora el {a:.0%}.')
        elif b is None or b < .2: base[c] = max(b or 0, min(a, .19))   # raro: se apunta sin avisar, y sin pasar nunca por habitual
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
    """Lo nuestro: horario del día, fotos de las estadísticas y puente de Cloudflare.
    Devuelve problemas, qué se ha podido mirar, líneas y estaciones con tren, trenes de hoy y ayer, y cuántos deberían circular ahora."""
    out, mirado, red, tids, circulan = {}, {'horario', 'fotos', 'puente'}, None, set(), 0
    ymd, m = ahora.strftime('%Y%m%d'), ahora.hour * 60 + ahora.minute
    try:
        P = get(RAMA + 'horarios/rod_pack.json')
        hoy = P['days'].index(ymd) if ymd in P['days'] else None
        gen = datetime.datetime.fromisoformat(P['gen'].replace('Z', '+00:00'))
        horas = (ahora - (gen if gen.tzinfo else gen.replace(tzinfo=TZ))).total_seconds() / 3600
        if hoy is None: out['horario'] = ('El horario no incluye el día de hoy', f'Días que tiene: {", ".join(P["days"])}.')
        elif horas > 36: out['horario'] = ('El horario no se renueva', f'El último es de hace {horas:.0f} horas.')
        red = {'líneas': sorted({P['routes'][t[2]][0] for t in P['trips']}),
               'estaciones': sorted({P['stops'][x][3] for k in {t[1] for t in P['trips']} for x in P['pats'][k][0]})}
        for i, t in enumerate(P['trips']):
            if hoy is None or t[0] not in (hoy, hoy - 1): continue
            tids.add(P['tids'][i])
            circulan += t[0] == hoy and t[3] <= m <= t[3] + P['pats'][t[1]][1][-2]
    except Exception as e:
        out['horario'] = ('No se puede leer el horario', f'{type(e).__name__}: {e}'[:200])
    try:
        H = get(RAMA + 'stats/hoy.json')
        viejo = (ahora - datetime.datetime.fromisoformat(H['upd'])).total_seconds() / 60
        if viejo > 90: out['fotos'] = ('Las estadísticas se han parado', f'La última foto es de hace {viejo:.0f} min.')
        ult = [(s['n'], s['n'] + s.get('nd', 0)) for s in H['snaps'][-3:]]
        if len(ult) == 3 and all(t >= MIN for _, t in ult):
            mirado.add('retrasos')
            if all(n < .1 * t for n, t in ult):
                out['retrasos'] = ('Casi ningún tren lleva retraso conocido', f'En la última foto, {ult[-1][0]} de {ult[-1][1]} trenes. Pasó el 18/12/2026.')
    except Exception as e:
        out['fotos'] = ('No se pueden leer las estadísticas', f'{type(e).__name__}: {e}'[:200])
    try:
        e = get(PUENTE)['est']
        viejo = ahora.timestamp() / 60 - e['at'] / 6e4
        if viejo > 15: out['puente'] = ('El puente de Cloudflare no actualiza el estado de las líneas', f'El último cálculo es de hace {viejo:.0f} min. Puede haber pasado el límite de CPU del plan gratuito: mirar rodalies › Métricas.')
    except Exception as e:
        out['puente'] = ('El puente de Cloudflare no responde', f'{type(e).__name__}: {e}'[:200])
    return out, mirado, red, tids, circulan


def posiciones(vp, tids, ahora):
    """Trenes que no están en el horario y posiciones viejas."""
    out, ids = {}, [e['vehicle']['trip']['tripId'] for e in vp]
    fuera = [t for t in ids if t not in tids]
    if len(fuera) > .2 * len(ids): out['trenes|fuera'] = ('Muchos trenes de Renfe no están en el horario', f'{len(fuera)} de {len(ids)}. Por ejemplo: {", ".join(fuera[:5])}.')
    edad = statistics.median(abs(ahora.timestamp() - float(e['vehicle'].get('timestamp') or 0)) for e in vp) / 60
    if edad > 10: out['trenes|viejas'] = ('Las posiciones de Renfe no son de ahora', f'La mitad de los trenes tienen una hora que difiere más de {edad:.0f} min de la real.')
    return out


def revisa(E, F, mal, prop, mirado, red, tids, circulan, ahora):
    """Compara con el estado E (lo cambia). Devuelve los avisos nuevos y los resueltos, [clave, motivo]."""
    base, av, vis = E.setdefault('base', {}), E.setdefault('avisados', {}), {}
    ok = {'propio|' + k for k in mirado} | {'caida|' + n for n in F}   # lo que de verdad se ha podido mirar en esta pasada
    vis.update({'caida|' + n: (f'{n}: no responde', e) for n, e in mal.items()})
    vis.update({'propio|' + k: v for k, v in prop.items()})
    for n, regs in F.items():
        if n != 'Rodalies avisos' and circulan >= MIN:
            ok.add('vacia|' + n)
            if not regs: vis['vacia|' + n] = (f'{n}: llega vacío', f'Responde, pero sin ningún registro que se reconozca, y ahora deberían circular {circulan} trenes.')
        if len(regs) < MIN_REG.get(n, MIN): continue
        if n not in base: base[n] = parte(regs)
        ok.add(n); vis.update(compara(n, base[n], regs, av))
    vp = F.get('Renfe posiciones', [])
    if len(vp) >= MIN and tids and ahora.hour >= 5:   # antes de las 5 aún circulan trenes de ayer, que en Año Nuevo ya no están en el horario
        ok.add('trenes'); vis.update(posiciones(vp, tids, ahora))
    if red:
        ok.add('red')
        for k, v in red.items():
            a = E.setdefault('servicio', {}).setdefault(k, v)
            vis.update({f'red|nuevo|{k}|{x}': (f'Renfe añade en {k}: {x}', 'No estaba en los horarios anteriores.') for x in set(v) - set(a)})
            vis.update({f'red|falta|{k}|{x}': (f'Renfe quita de {k}: {x}', 'No sale ningún tren en los próximos 9 días.') for x in set(a) - set(v)})
    # solo cuenta como otra hora si ha pasado casi una desde la anterior; lo que esta vez no se ha podido mirar conserva su cuenta
    otra = 'visto' not in E or (ahora - datetime.datetime.fromisoformat(E['visto'])).total_seconds() > 45 * 60
    fuente = lambda c: c if c in ok else c.split('|')[0]
    ant = E.get('seguidas', {})
    seg = {c: max(1, ant.get(c, 0) + otra) for c in vis} | {c: k for c, k in ant.items() if c not in vis and fuente(c) not in ok}
    nuevos = [{'clave': c, 'titulo': vis[c][0], 'texto': vis[c][1]} for c in vis
              if c not in av and seg[c] >= (CAIDAS if c.startswith('caida|') else SEGUIDAS)]
    for a in nuevos: av[a['clave']] = ahora.isoformat(timespec='minutes')
    res = []
    for c, f in list(av.items()):
        dias = (ahora - datetime.datetime.fromisoformat(f)).days
        nuevo, falta = '|nuevo|' in c, '|falta|' in c
        if fuente(c) in ok and (nuevo and dias >= DIAS_NUEVO or falta and dias >= DIAS_FALTA):
            asume(E, F, c); res.append([c, 'Llevaba días igual: se da por habitual.'])
        elif c not in vis and fuente(c) in ok:
            if nuevo and c[0] != 'r': E['base'][c.split('|')[0]].setdefault(c.split('|', 2)[2], .01)   # ya visto: si va y viene, no avisa cada vez
            res.append([c, 'Ha vuelto a como estaba antes.' if nuevo else 'Ha vuelto a la normalidad.'])
    for c, _ in res: del av[c]; seg.pop(c, None)
    E['seguidas'], E['visto'] = seg, ahora.isoformat(timespec='minutes')
    return nuevos, res


def asume(E, F, clave):
    """Un cambio que se queda pasa a ser lo habitual."""
    n, tipo, c = clave.split('|', 2)
    if n == 'red':
        k, x = c.split('|')
        E['servicio'][k] = sorted(set(E['servicio'][k]) | {x} if tipo == 'nuevo' else set(E['servicio'][k]) - {x})
    elif F.get(n): E['base'][n][c] = parte(F[n]).get(c, 0)


if __name__ == '__main__':
    ruta = sys.argv[1]
    try:
        with open(ruta) as f: E = json.load(f)
    except FileNotFoundError:
        E = {}
    primera, ahora = not E, datetime.datetime.now(TZ)
    F, mal = lee()
    prop, mirado, red, tids, circulan = propio(ahora)
    nuevos, res = revisa(E, F, mal, prop, mirado, red, tids, circulan, ahora)
    if primera: nuevos.append({'clave': 'inicio', 'titulo': 'El vigía empieza de cero', 'texto': 'No había estado guardado: lo que hay ahora se toma como lo habitual, aunque esté mal.'})
    E.pop('red', None)
    for n, o in ((ruta, E), ('avisos.json', nuevos), ('resueltos.json', res)):
        with open(n, 'w') as f: json.dump(o, f, ensure_ascii=False, indent=1)
    print({n: len(r) for n, r in F.items()}, 'sin respuesta:', mal, 'propio:', prop, 'circulan:', circulan)
    print('en observación:', E['seguidas'], 'avisos:', [a['titulo'] for a in nuevos], 'resueltos:', res)
