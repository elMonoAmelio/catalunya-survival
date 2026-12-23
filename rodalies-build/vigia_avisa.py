# Pasa los avisos de vigia.py a incidencias de GitHub, que se los manda por correo al dueño del repositorio (MonkiSoft)
#   vigia_avisa.py DIR         lee avisos.json, resueltos.json y estado.json de DIR
#   vigia_avisa.py parado F    (desde stats.yml) avisa una sola vez si el vigía lleva más de 4 h sin mirar; F es su estado.json
import datetime, json, os, re, subprocess, sys

PARADO = 'El vigía de Renfe se ha parado'   # si este guion se ejecuta con DIR, es que ha vuelto


def gh(*a):
    return subprocess.run(('gh', *a), check=True, capture_output=True, text=True).stdout


def limpio(t):
    """Texto que viene de fuera: sin menciones a nadie, sin HTML y en una línea."""
    return re.sub(r'[@<>`\r\n]+', ' ', t)


def marca(claves):
    return '<!-- vigia:' + json.dumps(sorted(claves)).replace('>', '\\u003e').replace('<', '\\u003c') + ' -->'


def claves(cuerpo):
    m = re.search(r'<!-- vigia:(\[.*?\]) -->', cuerpo or '')
    return json.loads(m.group(1)) if m else []


def incidencias():
    """Las abiertas por el vigía. Con la lista normal: «gh issue list --app» no las encontraba y el aviso se repetía (22/12, 5 correos)."""
    ruta = f"repos/{os.environ['GITHUB_REPOSITORY']}/issues?state=open&creator=github-actions%5Bbot%5D&per_page=100"
    return json.loads(gh('api', ruta))


def parado(f):
    visto = datetime.datetime.fromisoformat(json.load(open(f))['visto'])
    if datetime.datetime.now(datetime.timezone.utc) - visto < datetime.timedelta(hours=4) or any(i['title'] == PARADO for i in incidencias()):
        return
    gh('issue', 'create', '--title', PARADO, '--body', 'Lleva más de 4 horas sin mirar los datos de Renfe. Se cierra sola cuando vuelva.', '--assignee', os.environ['GITHUB_REPOSITORY_OWNER'])


def main(d):
    lee = lambda n: json.load(open(os.path.join(d, n)))
    avisos, resueltos, siguen = lee('avisos.json'), dict(lee('resueltos.json')), lee('estado.json')['avisados']
    abiertas = incidencias()
    ya = {c for i in abiertas for c in claves(i['body'])}
    avisos = [a for a in avisos if a['clave'] not in ya]
    if avisos:
        titulo = avisos[0]['titulo'] if len(avisos) == 1 else f'{len(avisos)} cambios en los datos de Renfe o Rodalies'
        cuerpo = '\n'.join(f"- **{limpio(a['titulo'])}**. {limpio(a['texto'])}" for a in avisos)
        gh('issue', 'create', '--title', limpio(titulo), '--body', cuerpo + '\n\nSe cierra sola: no hay que hacer nada en GitHub.\n\n' + marca(a['clave'] for a in avisos),
           '--assignee', os.environ['GITHUB_REPOSITORY_OWNER'])
    for i in abiertas:
        c = claves(i['body'])
        if c and not any(x in siguen for x in c) or i['title'] == PARADO:
            gh('issue', 'close', str(i['number']), '--comment', next((resueltos[x] for x in c if x in resueltos), 'El vigía está en marcha.'))


if __name__ == '__main__':
    parado(sys.argv[2]) if sys.argv[1] == 'parado' else main(sys.argv[1])
