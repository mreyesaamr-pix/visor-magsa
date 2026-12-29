"""Reúne titulares sobre el Fenómeno El Niño en el Perú y los guarda en noticias.json.
Usa solo RSS públicos y la biblioteca estándar. Si ninguna fuente responde termina con error y no se publica nada."""
import datetime as dt, email.utils, html, json, re, sys, time, unicodedata, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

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


def main(dest):
    now, got = dt.datetime.now(dt.timezone.utc), []
    for name, base, extra in (('google', G, ' when:7d'), ('bing', B, '')):
        for q in Q:
            try:
                req = urllib.request.Request(base + urllib.parse.quote(q + extra), headers={'User-Agent': 'Mozilla/5.0 (compatible; lector-rss)'})
                with urllib.request.urlopen(req, timeout=20) as r:
                    l = parse(r.read(), now)
                print(name, q, len(l))
                got.append(l)
            except Exception as e:
                print(name, q, 'ERROR', e)
            time.sleep(1)
        if sum(map(len, got)) >= 10:
            break
    items = merge(got)
    if not items:
        sys.exit('Ninguna fuente devolvió titulares')
    with open(dest, 'w', encoding='utf-8') as f:
        json.dump({'updated': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'items': items}, f, ensure_ascii=False, indent=1)
    print(len(items), 'titulares')


if __name__ == '__main__':
    main(sys.argv[1])
