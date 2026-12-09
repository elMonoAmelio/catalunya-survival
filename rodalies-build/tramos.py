# Tiempo real de cada tramo de Rodalies, todas las líneas (MonkiSoft).
# Cada 30 s se lee dónde está cada tren (posiciones de Renfe). Cuando la parada a la que se refiere un tren
# avanza de X a la siguiente, el tren acaba de salir (o pasar) de X: se apunta la hora (mitad entre las dos lecturas).
# Con dos salidas seguidas X → Y del mismo tren: tiempo real del tramo = salida Y − salida X, y se compara con el horario.
#
#   tramos.py DIR leer      una lectura (estado en DIR/tramos_estado.json, tramos de hoy en DIR/tramos_hoy.json)
#   tramos.py DIR publicar  cierra los días acabados en DIR/tramos_dias.json (45 días) y escribe DIR/tramos.json
#
# tramos.json: {"gen", "dias": {tipo: n}, "fuera", "lineas": {línea: trenes medidos}, "seg": {"línea:X>Y": [horario s, trenes, días, mediana real−horario s, p25, p75]}, "otros": {"navidad"|"festivo": {...}}}
import json, os, re, sys, datetime, zoneinfo
from fuentes import get, renfe

TZ = zoneinfo.ZoneInfo('Europe/Madrid')
PACK_URL = 'https://raw.githubusercontent.com/elMonoAmelio/catalunya-survival/horarios/rod_pack.json'
MAX_HUECO = 150   # s entre dos lecturas: más, y no se sabe bien cuándo salió
DIAS = 45
CAIDO_MAX = 3600   # s: un día con más de 1 h sin posiciones de Renfe en horas de servicio (boicot, corte) no cuenta
LECTURA = 30       # s entre lecturas


def rd(d, n, x=None):
    try:
        with open(os.path.join(d, n)) as f:
            return json.load(f)
    except Exception:
        return x


def wr(d, n, o):
    tmp = os.path.join(d, n + '.tmp')
    with open(tmp, 'w') as f:
        json.dump(o, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, os.path.join(d, n))


def horario(d, ymd):
    """Por tripId de hoy (y de ayer, trenes de madrugada): línea, paradas (ids), salida de cada una y llegada al final según horario (s)."""
    P = rd(d, 'tramos_pack.json')
    if not P or ymd not in P.get('days', []):
        P = get(PACK_URL, 30)
        wr(d, 'tramos_pack.json', P)
    k = P['days'].index(ymd)
    out = {}
    for i, (day, pat, rt, t0, num) in enumerate(P['trips']):
        if day not in (k, k - 1):
            continue
        stops, t = P['pats'][pat][:2]
        out[P['tids'][i]] = (P['routes'][rt][0], [P['stops'][s][3] for s in stops], [(t0 + t[2 * j + 1]) * 60 for j in range(len(stops))], (t0 + t[2 * len(stops) - 2]) * 60)
    return out


def apunta(T, linea, x, y, real, plan):
    # tramos imposibles fuera: Renfe a veces deja la posición quieta con la hora al día (4/12, Sant Adrià) y luego el tren «salta»
    if plan > 0 and plan / 2 <= real <= 2 * plan + 600:
        s = T['seg'].setdefault(linea + ':' + x + '>' + y, {'p': [], 'd': []})
        s['p'].append(plan)
        s['d'].append(round(real - plan))


def leer(d, vp=None, ahora=None):
    ahora = ahora or datetime.datetime.now(TZ)
    ymd = ahora.strftime('%Y%m%d')
    vp = vp if vp is not None else renfe('vehicle_positions.json', 8)
    H = horario(d, ymd)
    E = rd(d, 'tramos_estado.json', {})
    if E.get('ymd') != ymd:
        E = {'ymd': ymd, 'tr': {}}
    T = rd(d, 'tramos_hoy.json', {})
    if T.get('day') != ymd:
        T.get('day') and wr(d, 'tramos_ayer.json', T)   # se cierra al publicar
        T = {'day': ymd, 'seg': {}, 'sin_horario': {}, 'caido': 0}
    medianoche = ahora.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    # Renfe sin posiciones de Rodalies mientras el horario tiene 6 trenes o más circulando (misma regla que la app): tiempo caído del día
    t = ahora.timestamp() - medianoche
    if not any(((e.get('vehicle') or {}).get('trip') or {}).get('tripId', '').startswith('51') for e in vp.get('entity', [])) \
            and sum(1 for _, _, sale, llega in H.values() if sale[0] <= t <= llega) >= 6:
        T['caido'] = T.get('caido', 0) + LECTURA
    vistos = set()
    for e in vp.get('entity', []):
        v = e.get('vehicle') or {}
        tid = (v.get('trip') or {}).get('tripId', '')
        sid, ts = v.get('stopId') or '', int(v.get('timestamp') or 0)
        if not tid.startswith('51') or not sid or not ts:
            continue
        vistos.add(tid)
        h = H.get(tid)
        if not h:
            lab = ((v.get('vehicle') or {}).get('label') or '').split('-')[0]
            T['sin_horario'][lab] = T['sin_horario'].get(lab, 0) + 1   # para ver si alguna línea se queda fuera
            continue
        linea, paradas, sale, llega = h
        st = v.get('currentStatus') or ''
        prev = E['tr'].get(tid)
        if prev and ts <= prev['ts']:
            continue   # Renfe no ha mandado nada nuevo de este tren
        E['tr'][tid] = {'s': sid, 'st': st, 'ts': ts, 'p': (prev or {}).get('p', {})}
        if not prev or sid not in paradas or prev['s'] not in paradas or ts - prev['ts'] > MAX_HUECO:
            continue
        i0, i1 = paradas.index(prev['s']), paradas.index(sid)
        ant = prev.get('p') or {}
        if i1 == i0 + 1:
            # sale de X (la parada avanza una): tramo anterior W → X entre dos salidas
            x, t = paradas[i0], (prev['ts'] + ts) / 2 - medianoche
            E['tr'][tid]['p'] = {x: t}
            if i0 > 0 and paradas[i0 - 1] in ant:
                apunta(T, linea, paradas[i0 - 1], x, t - ant[paradas[i0 - 1]], sale[i0] - sale[i0 - 1])
        elif i1 == i0 == len(paradas) - 1 and st == 'STOPPED_AT' and prev.get('st') != 'STOPPED_AT' and paradas[i0 - 1] in ant:
            # llega al final: último tramo, de la salida de la penúltima a la llegada
            t = (prev['ts'] + ts) / 2 - medianoche
            apunta(T, linea, paradas[i0 - 1], paradas[i0], t - ant[paradas[i0 - 1]], llega - sale[i0 - 1])
            E['tr'][tid]['p'] = {}
        # si se salta paradas (tramos de menos de una lectura), no se sabe cuándo pasó por cada una: no se apunta
    # trenes que ya no salen: fuera del estado
    E['tr'] = {k: v for k, v in E['tr'].items() if k in vistos or ahora.timestamp() - v['ts'] < 1800}
    wr(d, 'tramos_estado.json', E)
    wr(d, 'tramos_hoy.json', T)
    return T


def cuartiles(xs):
    xs = sorted(xs)
    q = lambda f: xs[min(len(xs) - 1, int(f * (len(xs) - 1) + .5))]
    return q(.25), q(.5), q(.75)


# tipo de día: lo que usa la app sale solo de laborables normales (en festivos y en las vacaciones de Navidad
# los trenes van más vacíos, paran menos y recuperan más: el margen saldría más grande que un día cualquiera)
FESTIVOS = {'0101', '0106', '1225', '1226'}


def tipo_dia(ymd):
    d = datetime.date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:]))
    if d.weekday() >= 5 or ymd[4:] in FESTIVOS:
        return 'festivo'
    if ymd[4:] >= '1222' or ymd[4:] <= '0107':
        return 'navidad'
    return 'normal'


def resumen_dia(T):
    if T.get('caido', 0) > CAIDO_MAX:
        return {'day': T['day'], 'seg': {}, 'fuera': 'Renfe sin posiciones %d min' % (T['caido'] // 60)}
    seg = {}
    for k, s in T.get('seg', {}).items():
        if s['d']:
            p25, med, p75 = cuartiles(s['d'])
            seg[k] = [cuartiles(s['p'])[1], len(s['d']), med, p25, p75]
    return {'day': T['day'], 'seg': seg}


def junta(dias):
    """Por tramo: mediana de las medianas de cada día (pesadas por trenes) y su dispersión."""
    acc = {}
    for x in dias:
        for k, (s, n, med, p25, p75) in x['seg'].items():
            a = acc.setdefault(k, {'s': s, 'm': [], 'q1': [], 'q3': [], 'd': 0})
            a['s'] = s
            a['d'] += 1
            a['m'] += [med] * n
            a['q1'] += [p25] * n
            a['q3'] += [p75] * n
    return {k: [a['s'], len(a['m']), a['d'], cuartiles(a['m'])[1], cuartiles(a['q1'])[1], cuartiles(a['q3'])[1]] for k, a in acc.items()}


def publicar(d, ahora=None):
    ahora = ahora or datetime.datetime.now(TZ)
    D = rd(d, 'tramos_dias.json', {'days': []})
    A = rd(d, 'tramos_ayer.json')
    if A and A.get('day') and all(x['day'] != A['day'] for x in D['days']):
        D['days'] = sorted(D['days'] + [resumen_dia(A)], key=lambda x: x['day'])[-DIAS:]
        wr(d, 'tramos_dias.json', D)
    A and os.remove(os.path.join(d, 'tramos_ayer.json'))
    dias = [x for x in D['days'] + [resumen_dia(rd(d, 'tramos_hoy.json', {'day': '', 'seg': {}}))] if x['day']]
    por_tipo = {t: [x for x in dias if x['seg'] and tipo_dia(x['day']) == t] for t in ('normal', 'navidad', 'festivo')}
    seg = junta(por_tipo['normal'])
    lineas = {}
    for k, v in seg.items():
        l = k.split(':')[0]
        lineas[l] = lineas.get(l, 0) + v[1]
    wr(d, 'tramos.json', {
        'note': 'Rodalies (MonkiSoft): tiempo real de cada tramo comparado con el horario. seg "línea:X>Y": [horario s, trenes, días, mediana real−horario s, p25, p75], solo laborables normales; «otros»: lo mismo en festivos y en laborables de Navidad, para comparar. Días con más de 1 h sin posiciones de Renfe no cuentan',
        'gen': ahora.strftime('%Y-%m-%dT%H:%M'),
        'dias': {t: len(v) for t, v in por_tipo.items()},
        'fuera': [x['day'] + ': ' + x['fuera'] for x in dias if x.get('fuera')],
        'lineas': dict(sorted(lineas.items())),
        'seg': seg,
        'otros': {t: junta(por_tipo[t]) for t in ('navidad', 'festivo')}
    })


if __name__ == '__main__':
    d, que = sys.argv[1], sys.argv[2]
    os.makedirs(d, exist_ok=True)
    leer(d) if que == 'leer' else publicar(d)
