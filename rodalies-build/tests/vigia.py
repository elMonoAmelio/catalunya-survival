# Pruebas del vigía (MonkiSoft): python3 rodalies-build/tests/vigia.py
import copy, datetime, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import vigia as v, vigia_avisa as a

T0 = datetime.datetime(2026, 12, 22, 12, 37, tzinfo=v.TZ)
IDS = [f'51{i}' for i in range(100)]
RED = {'líneas': ['R1', 'R2'], 'estaciones': ['1']}
mal = []


def ok(nombre, bien, det=''):
    print(('  ✓ ' if bien else '  ✗ ') + nombre + ('' if bien else f' → {det}')); bien or mal.append(nombre)


def tu(n=100, delay=1.0, extra=0.0, rel=None):
    return [{'id': str(i), 'tripUpdate': {'trip': {'tripId': IDS[i], 'scheduleRelationship': rel if rel and i == 0 else 'SCHEDULED'},
             'stopTimeUpdate': [{'arrival': {'time': '1'}, 'stopId': 'x'}], **({'delay': 0} if i < delay * n else {}), **({'motivo': 1} if i < extra * n else {})}} for i in range(n)]


class Vigia:
    def __init__(s): s.E, s.t = {}, T0
    def pasa(s, tu_=None, vp=100, horas=1, falla=(), prop=None, mirado=('horario', 'fotos', 'puente', 'retrasos'), red=RED, tids=IDS, circulan=100, edad=0):
        s.t += datetime.timedelta(hours=horas)
        F = {'Renfe retrasos': tu() if tu_ is None else tu_,
             'Renfe posiciones': [{'vehicle': {'trip': {'tripId': IDS[i]}, 'currentStatus': 'STOPPED_AT', 'timestamp': str(int(s.t.timestamp()) - edad)}} for i in range(vp)]}
        for f in falla: F.pop(f)
        s.E = copy.deepcopy(s.E)
        n, r = v.revisa(s.E, F, {f: 'timeout' for f in falla}, prop or {}, set(mirado), red, set(tids), circulan, s.t)
        return [x['titulo'] for x in n], [x[0] for x in r]


g = Vigia(); g.pasa(); ok('todo normal: nada', g.pasa() == ([], []))
ok('18/12, primera hora: aún nada', g.pasa(tu(delay=0)) == ([], []))
n, _ = g.pasa(tu(delay=0)); ok('18/12, segunda hora: avisa', n == ['Renfe retrasos: falta «tripUpdate.delay»'], n)
ok('no repite el aviso', g.pasa(tu(delay=0)) == ([], []))
x = g.pasa(tu(10, delay=0), vp=10, circulan=10); ok('de noche, con 10 trenes, no lo da por arreglado', x == ([], []), x)
x = g.pasa(tu(delay=.15)); ok('con el 15 % recuperado sigue abierto', x == ([], []), x)
x = g.pasa(falla=['Renfe retrasos']); ok('si Renfe no responde, tampoco lo cierra', x == ([], []), x)
x = g.pasa(); ok('al volver del todo, se cierra', x[1] == ['Renfe retrasos|falta|tripUpdate.delay'], x)
g = Vigia(); g.pasa(); g.pasa(tu(delay=0)); x = g.pasa(tu(delay=0), horas=.1); ok('dos pasadas en 6 minutos no son dos horas', x == ([], []), x)
g = Vigia(); g.pasa(); g.pasa([]); n, _ = g.pasa([]); ok('una fuente que llega vacía avisa', n == ['Renfe retrasos: llega vacío'], n)
g = Vigia(); g.pasa(); g.pasa([], vp=0, circulan=0); x = g.pasa([], vp=0, circulan=0); ok('vacía de madrugada: normal', x == ([], []), x)
g = Vigia(); g.pasa(); g.pasa(tu(extra=.05)); g.pasa(tu(extra=1)); n, _ = g.pasa(tu(extra=1)); ok('campo raro que pasa a llevarlo todos: avisa', n == ['Renfe retrasos: aparece «tripUpdate.motivo»'], n)
x = g.pasa(tu(extra=1), horas=24 * 8); ok('a la semana se da por habitual y se cierra', len(x[1]) == 1, x)
g.pasa(); n, _ = g.pasa(); ok('y si luego desaparece, avisa', n == ['Renfe retrasos: falta «tripUpdate.motivo»'], n)
g = Vigia(); g.pasa(); av = [t for k in range(12) for t in g.pasa(tu(rel='ADDED' if k % 4 < 2 else None))[0]]; ok('valor nuevo que va y viene: no más de un aviso por aparición', len(av) <= 3, av)
g = Vigia(); g.pasa(); g.pasa(red={**RED, 'estaciones': ['1', '2']}); n, _ = g.pasa(red={**RED, 'estaciones': ['1', '2']}); ok('estación nueva: avisa', n == ['Renfe añade en estaciones: 2'], n)
x = g.pasa(red=None); ok('sin horario un día, no la cierra', x == ([], []), x)
g = Vigia(); g.pasa(); g.pasa(edad=3600); n, _ = g.pasa(edad=3600); ok('posiciones congeladas: avisa', n == ['Las posiciones de Renfe no son de ahora'], n)
g = Vigia(); g.pasa(); c = [g.pasa(falla=['Renfe posiciones'])[0] for _ in range(4)]; ok('no responde: avisa a la cuarta hora', c == [[], [], [], ['Renfe posiciones: no responde']], c)
g = Vigia(); g.pasa(); P = {'retrasos': ('Sin retrasos', '')}; g.pasa(prop=P); g.pasa(prop=P); x = g.pasa(mirado=('horario', 'fotos', 'puente'), vp=5, tu_=tu(5), circulan=5); ok('«sin retrasos» no se cierra de noche', x == ([], []), x)
g = Vigia(); g.pasa(); [g.pasa(tu(extra=.1)) for _ in range(3)]; [g.pasa(tu(extra=.5)) for _ in range(3)]; g.pasa(tu(extra=1)); n, _ = g.pasa(tu(extra=1)); ok('campo que crece poco a poco: avisa', len(n) == 1, n)
g = Vigia(); g.pasa(tu(extra=.04)); g.pasa(tu(extra=.5)); g.pasa(tu(extra=.5)); g.pasa(tu(extra=.02)); x = g.pasa(tu(extra=.02)); ok('tras una huelga con muchos cancelados no inventa un cambio', x == ([], []), x)
g = Vigia(); g.pasa(); g.pasa(tu(extra=1)); g.pasa(tu(extra=1)); x = g.pasa(horas=24 * 8, falla=['Renfe retrasos']); ok('no da por habitual lo que no ha podido mirar', x == ([], []), x)
N = {**RED, 'estaciones': ['2']}; g = Vigia(); g.pasa(); g.pasa(red=N); g.pasa(red=N); x = g.pasa(red=N, horas=24 * 8)[1] + g.pasa(red=N)[1]; ok('una estación nueva no cierra el aviso de otra que falta', x == ['red|nuevo|estaciones|2'], x)
g = Vigia(); g.pasa(); av = [t for d in range(14) for t in g.pasa(tu(rel='ADDED'))[0] + g.pasa(tu(rel='ADDED'))[0] + g.pasa(horas=22)[0]]; ok('un valor que sale cada mañana avisa una sola vez', len(av) == 1, av)
k = ['Renfe|nuevo|a --> @type\n<b>', 'x']; ok('la marca aguanta texto raro', a.claves('hola\n' + a.marca(k)) == sorted(k) and '-->' not in a.marca(k)[:-4], a.marca(k))
ok('sin menciones ni HTML', not set('@<>`\n') & set(a.limpio('«@type» <img>\n`x`')))
print(f'  {len(mal)} fallos' if mal else '  Vigía: todo bien'); sys.exit(1 if mal else 0)
