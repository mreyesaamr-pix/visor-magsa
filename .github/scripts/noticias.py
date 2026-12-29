"""Reúne titulares sobre el Fenómeno El Niño en el Perú y los guarda en noticias.json.
Usa solo RSS públicos y la biblioteca estándar. Si ninguna fuente responde termina con error y no se publica nada."""
import datetime as dt, email.utils, html, json, os, re, sys, time, unicodedata, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

Q = ['fenómeno El Niño Perú', 'huaico Perú carretera', 'carretera bloqueada lluvias Perú', 'desborde río inundación Perú',
     'puente colapsa Perú lluvias', 'Sutran vías interrumpidas']
G = 'https://news.google.com/rss/search?hl=es-419&gl=PE&ceid=PE:es-419&q='
B = 'https://www.bing.com/news/search?format=rss&cc=PE&setlang=es&q='
KEY = re.compile(r'\b(nino costero|enfen|huaicos?|huaycos?|desbordes?|desborda\w*|inunda\w*|deslizamientos?|derrumbes?|aludes?|lluvias?|quebradas?|damnificad\w*|sutran|(carretera|via|vias|carreteras|puentes?|panamericana)\b.*\b(bloque\w*|interrump\w*|restring\w*|colaps\w*|cerrad\w*))')
# titulares de otros países que las búsquedas suelen traer
OUT = re.compile(r'\b(colombia|ecuador|bolivia|chile|mexico|argentina|brasil|venezuela|espana|guayaquil|bogota|quito|cali|medellin)\b')
PE = re.compile(r'\b(peru|peruan\w*|lima|piura|tumbes|lambayeque|chiclayo|trujillo|la libertad|ancash|cajamarca|arequipa|cusco|puno|ica|junin|huanuco|enfen|sutran|senamhi|indeci|panamericana)\b')
# publicaciones de redes sociales: suelen ser repeticiones o textos cortados
RED = re.compile(r'^(instagram|facebook|tiktok|x|x\.com|twitter|youtube|threads|reddit|linkedin)(\.com)?$')
norm = lambda s: ''.join(c for c in unicodedata.normalize('NFD', s) if not unicodedata.combining(c)).lower()


# ---- noticias del Norte: provincia de origen según el lugar que nombra el titular ----
# norte.json: lugar -> [[provincia, departamento]]; «?» = nombre repetido en otras zonas del país
LUGAR = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'norte.json'), encoding='utf-8'))
DEPS = {'ancash': 'Áncash', 'la libertad': 'La Libertad', 'cajamarca': 'Cajamarca', 'lambayeque': 'Lambayeque', 'piura': 'Piura', 'tumbes': 'Tumbes'}
QN = ['Piura lluvias', 'Piura carretera', 'Sullana OR Talara OR Paita OR Sechura lluvias', 'Ayabaca OR Huancabamba OR Morropón lluvias', 'Tumbes lluvias',
      'Lambayeque lluvias', 'Chiclayo OR Ferreñafe OR Olmos lluvias', 'Cajamarca lluvias OR huaico', 'Jaén OR Chota OR Cutervo OR "San Ignacio" lluvias OR carretera',
      '"La Libertad" lluvias OR huaico Perú', 'Trujillo OR Chepén OR Virú OR Otuzco OR Pataz lluvias Perú', 'Áncash lluvias OR huaico', 'Huaraz OR Chimbote OR Casma OR Huarmey lluvias']
sin = lambda s: ''.join(c for c in unicodedata.normalize('NFD', s) if not unicodedata.combining(c))
AFUERA = re.compile(r'\b(el salvador|honduras|guatemala|nicaragua|espana|venezuela|colombia|ecuador|bolivia|mexico|argentina|chile|cuba)\b')


def origen(t):
    """(provincia, departamento) del titular; provincia '' si solo nombra el departamento; None si no es del Norte."""
    x = re.sub(r'[^A-Za-z0-9]+', ' ', sin(t)).strip()
    if AFUERA.search(x.lower()) and not re.search(r'\bperu', x.lower()):
        return None
    x = re.sub(r'\bB ?A ?P (\w+)|San Ignacio de Sabaneta', ' ', x)  # buques y homónimos de fuera

    def pos(k):  # el nombre propio debe empezar con mayúscula
        return next((m.start() for m in re.finditer(r'\b' + k + r'\b', x.lower()) if x[m.start()].isupper() or x[m.start()].isdigit()), -1)
    dep = {v: pos(k) for k, v in DEPS.items() if pos(k) >= 0}
    seguro, dudoso = [], []
    for k, v in LUGAR.items():
        i = pos(k)
        if i >= 0:
            (dudoso if v[-1] == '?' else seguro).append((i, -len(k), [o for o in v if o != '?']))
    ctx = set(dep) | {o[1] for _, _, v in seguro for o in v}
    for l in (seguro, dudoso):
        for _, _, v in sorted(l, key=lambda z: z[:2]):
            v = [o for o in v if o[1] in dep] if dep else [o for o in v if l is seguro or o[1] in ctx]
            if len(v) == 1:
                return tuple(v[0])
    for _, _, v in sorted(seguro, key=lambda z: z[:2]):  # «se rompe en Talara y bloquea el paso hacia Tumbes»
        if len(v) == 1:
            return tuple(v[0])
    return ('', min(dep, key=dep.get)) if dep else None


def norte(items, top=100):
    out = []
    for n in items:
        o = origen(n['t'])
        if o:
            out.append({**n, 'p': o[0], 'dep': o[1]})
    return out[:top]


def parse(raw, now, days=7):
    out = []
    for it in ET.fromstring(raw).iter('item'):
        t = html.unescape(it.findtext('title') or '').strip()
        u = (it.findtext('link') or '').strip()
        s = (it.findtext('source') or '').strip()
        if not s:
            s = next((e.text.strip() for e in it if e.tag.endswith('}Source') and e.text), '')
        try:
            d = email.utils.parsedate_to_datetime(it.findtext('pubDate'))
        except (TypeError, ValueError):
            continue
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        if s and t.endswith(' - ' + s):
            t = t[:-len(s) - 3].strip()
        r = re.search(r'[?&]url=([^&]+)', u)
        if 'bing.com' in u and r:
            u = urllib.parse.unquote(r.group(1))
        s = re.sub(r'^https?://(www\.)?|/+$', '', s)
        n = norm(t)
        if RED.match(norm(s)):
            continue
        if not t or not re.match(r'https?://', u) or not (KEY.search(n) or 'El Niño' in t) or (OUT.search(n) and not PE.search(n)):
            continue
        if not now - dt.timedelta(days=days) <= d <= now + dt.timedelta(hours=1):
            continue
        out.append({'t': t[:220], 'u': u, 's': s[:60], 'd': d.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    return out


def merge(lists, top=80):
    seen, res = set(), []
    for n in sorted((x for l in lists for x in l), key=lambda x: x['d'], reverse=True):
        k = re.sub(r'\W+', '', norm(n['t']))[:80]
        if k not in seen:
            seen.add(k)
            res.append(n)
    return res[:top]


def bajar(qs, minimo):
    now, got = dt.datetime.now(dt.timezone.utc), []

    def una(x):
        name, q, url = x
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; lector-rss)'})
            with urllib.request.urlopen(req, timeout=20) as r:
                l = parse(r.read(), now)
            print(name, q, len(l))
        except Exception as e:
            print(name, q, 'ERROR', e)
            l = []
        time.sleep(1)
        return l
    for name, base, extra in (('google', G, ' when:7d'), ('bing', B, '')):
        with ThreadPoolExecutor(3) as ex:
            got += ex.map(una, [(name, q, base + urllib.parse.quote(q + extra)) for q in qs])
        if sum(map(len, got)) >= minimo:
            break
    return got


def main(dest):
    pais, reg = bajar(Q, 10), bajar(QN, 5)
    items = merge(pais)
    if not items:
        sys.exit('Ninguna fuente devolvió titulares')
    nor = norte(merge(pais + reg, 2000))
    with open(dest, 'w', encoding='utf-8') as f:
        json.dump({'updated': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'items': items, 'norte': nor}, f, ensure_ascii=False, indent=1)
    print(len(items), 'titulares,', len(nor), 'del Norte')


if __name__ == '__main__':
    main(sys.argv[1])
