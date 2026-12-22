# Pasa los avisos de vigia.py a incidencias de GitHub, que se los manda por correo al dueño del repositorio (MonkiSoft)
#   vigia_avisa.py DIR   lee avisos.json, resueltos.json y estado.json de DIR
import json, os, re, subprocess, sys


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


def main(d):
    lee = lambda n: json.load(open(os.path.join(d, n)))
    avisos, resueltos, siguen = lee('avisos.json'), dict(lee('resueltos.json')), lee('estado.json')['avisados']
    abiertas = json.loads(gh('issue', 'list', '--app', 'github-actions', '--state', 'open', '--limit', '200', '--json', 'number,body'))
    ya = {c for i in abiertas for c in claves(i['body'])}
    avisos = [a for a in avisos if a['clave'] not in ya]
    if avisos:
        titulo = avisos[0]['titulo'] if len(avisos) == 1 else f'{len(avisos)} cambios en los datos de Renfe o Rodalies'
        cuerpo = '\n'.join(f"- **{limpio(a['titulo'])}**. {limpio(a['texto'])}" for a in avisos)
        gh('issue', 'create', '--title', limpio(titulo), '--body', cuerpo + '\n\nSe cierra sola: no hay que hacer nada en GitHub.\n\n' + marca(a['clave'] for a in avisos),
           '--assignee', os.environ['GITHUB_REPOSITORY_OWNER'])
    for i in abiertas:
        c = claves(i['body'])
        if any(x in resueltos for x in c) and not any(x in siguen for x in c):
            gh('issue', 'close', str(i['number']), '--comment', next(resueltos[x] for x in c if x in resueltos))


if __name__ == '__main__':
    main(sys.argv[1])
