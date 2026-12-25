#!/usr/bin/env python3
"""Rebuild the topic pages and everything that depends on quote tags.

Inputs (the only two files to edit):
  assets/tree.json          the topic tree: Part > Topic > Subtopic > fine tag
  assets/quotes-index.json  every quote; "tags" holds only tag slugs:
                            "topic", "topic/subtopic" or "topic/subtopic/fine"
Also read: tools/redirects.json (old URL -> new node, kept so old links work);
tools/author-traditions.json (author slug -> tradition label shown on every quotation).

Run from anywhere:  python3 tools/build.py
Also stamps a fresh ?v=YYYYMMDD-githash on every HTML link to style.css / site.js;
site.js reads that same token and appends it to tree.json / quotes-index.json / authors.json fetches.
"""
import json, os, re, glob, html, random, collections, unicodedata, sys, urllib.parse, subprocess, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
def asset_version():
    """Fresh cache-bust token for CSS/JS/JSON: YYYYMMDD-shortgit."""
    day = time.strftime('%Y%m%d')
    try:
        h = subprocess.check_output(
            ['git', 'rev-parse', '--short=7', 'HEAD'], cwd=ROOT,
            stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        h = time.strftime('%H%M%S')
    return f'{day}-{h}'
ASSET_V = asset_version()
esc = lambda s: html.escape(s, quote=True)
rd = lambda f: open(f, encoding='utf-8').read()
WROTE = set()
def wr(f, s):
    os.makedirs(os.path.dirname(f) or '.', exist_ok=True)
    if not os.path.exists(f) or rd(f) != s:
        open(f, 'w', encoding='utf-8').write(s)
    WROTE.add(f)
def qs(n): return f'{n} quotation' + ('' if n == 1 else 's')

TREE = json.load(open('assets/tree.json', encoding='utf-8'))
Q = json.load(open('assets/quotes-index.json', encoding='utf-8'))
BYID = {q['id']: q for q in Q}
TRAD = {k: v for k, v in json.load(open('tools/author-traditions.json', encoding='utf-8')).items() if not k.startswith('_')}
_notr = sorted({q['a'] for q in Q if not TRAD.get(q['as_'])})
if _notr: sys.exit('no tradition set for (add to tools/author-traditions.json): ' + '; '.join(_notr))
from urllib.parse import quote_plus as _qp
for _q in Q:   # the index no longer stores the Share-on-X link (it made the file 2x bigger); rebuild it here for the static pages
    if not _q.get('x'):
        _q['x'] = 'https://x.com/intent/post?text=' + _qp('\u201c' + _q['t'] + '\u201d\n\n\u2014 ' + _q['a'] + ', ' + _q['w'] + (', ' + _q['l'] if _q['l'] else '')) + '&url=' + _qp('https://5solasquotes.github.io/quote/%s.html' % _q['id']) + '&via=5Solas'


# ---------------------------------------------------------------- the tree
PARTS = TREE['parts']
TOPIC, SUBT, FINE, PART_OF = {}, {}, {}, {}
for p in PARTS:
    for t in p['topics']:
        assert t['slug'] not in TOPIC, 'duplicate topic slug ' + t['slug']
        TOPIC[t['slug']] = t; PART_OF[t['slug']] = p
        for s in t['subtopics']:
            SUBT[t['slug'] + '/' + s['slug']] = s
            for f in s.get('fine', []):
                FINE[t['slug'] + '/' + s['slug'] + '/' + f['slug']] = f
POLEMICS = {t['slug'] for p in PARTS if p['slug'] == 'polemics' for t in p['topics']}
_names = collections.Counter(s['name'] for k, s in SUBT.items() if k.split('/')[0] not in POLEMICS)

def url(key):
    """site path of a node: 'part:x', 'topic', 'topic/sub', 'topic/sub/fine'"""
    if key.startswith('part:'): return f'topics/{key[5:]}.html'
    return f'topics/{key}.html'
def pill(key):
    """(name, url) shown on a quote for one of its tags"""
    b = key.split('/')
    if len(b) == 1: return TOPIC[b[0]]['name'], url(key)
    if len(b) == 3: return pill('/'.join(b[:2]))[0] + ' › ' + FINE[key]['name'], url(key)
    n = SUBT[key]['name']
    if b[0] in POLEMICS or _names[n] > 1: n = TOPIC[b[0]]['name'] + ': ' + n
    return n, url(key)

# ------------------------------------------------- quote sets per node
SETS = collections.defaultdict(list)          # node key -> quotes (unique, index order)
def addto(k, q):
    if not SETS[k] or SETS[k][-1] is not q:
        if q not in SETS[k]: SETS[k].append(q)
errors = []
for q in Q:
    if not q.get('tags'): errors.append(f'{q["id"]}: no tags')
    for k in q.get('tags', []):
        b = k.split('/')
        if (len(b) == 1 and k not in TOPIC) or (len(b) == 2 and k not in SUBT) or (len(b) == 3 and k not in FINE) or len(b) > 3:
            errors.append(f'{q["id"]}: unknown tag "{k}"'); continue
        t = b[0]
        addto('part:' + PART_OF[t]['slug'], q); addto(t, q)
        if len(b) >= 2: addto('/'.join(b[:2]), q)
        if len(b) == 3: addto(k, q)
if errors: sys.exit('Tag errors:\n' + '\n'.join(errors))
N = lambda k: len(SETS.get(k, []))
# Every category in tree.json gets a page and a line in the outline, filled or not:
# empty ones show "No quotations filed here yet." and fill up when quotes are tagged to them.

# ------------------------------------------------------ shared markup
def page_shell(src, depth):
    """head and footer from a page at the given depth, with prefixes made generic"""
    p = '../' * depth
    h, f = src[:src.index('<main')], src[src.index('</main>'):]
    return h.replace(p, '{P}') if p else h, f.replace(p, '{P}') if p else f
SHELL_SRC = rd('topics/index.html')
HEAD, FOOT = page_shell(SHELL_SRC, 1)
def head(pre, title, desc):
    h = HEAD.replace('{P}', pre)
    h = re.sub(r'<title>.*?</title>', f'<title>{esc(title)} · 5 Solas Quotes</title>', h, count=1)
    h = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{esc(desc)}">', h, count=1)
    if '<meta name="description"' not in h: h = h.replace('</title>', f'</title><meta name="description" content="{esc(desc)}">', 1)
    return h
def foot(pre): return FOOT.replace('{P}', pre)

def tag_segs(k):
    """[(label, url), ...] for one tag: a fine tag is two links, 'Subtopic' then 'Fine'; anything else is one link"""
    b = k.split('/')
    if len(b) == 3: return [(pill('/'.join(b[:2]))[0], url('/'.join(b[:2]))), (FINE[k]['name'], url(k))]
    return [pill(k)]
def tags_html(q, pre, here=()):
    """where a quote is filed: plain text links, each name goes to its own page"""
    ks = list(q['tags'])
    if here: ks = [k for k in ks if k in here] + [k for k in ks if k not in here]
    return ''.join(f'<span class="t{" here" if k in here else ""}">' + ' › '.join(f'<a href="{pre}{u}">{esc(n)}</a>' for n, u in tag_segs(k)) + '</span>' for k in ks)
def tradition_of(q):
    """tradition label for this quote's author; empty only if the slug is missing from the table"""
    return TRAD.get(q['as_'], '')
def caption(q, pre):
    """attribution on two lines: 'Author:' (linked to the author page) plus a tradition pill, then 'Work:' with the place in it"""
    tr = tradition_of(q)
    pill = f' <span class="trad">{esc(tr)}</span>' if tr else ''
    return (f'<span class="by"><span class="lbl">Author:</span> <a href="{pre}authors/{q["as_"]}.html">{esc(q["a"])}</a>{pill}</span>'
           f'<span class="wk"><span class="lbl">Work:</span> <cite>{esc(q["w"])}</cite>' + (f', {esc(q["l"])}' if q['l'] else '') + '</span>')
def src_link(q):
    """free online copy, from u/ul. Empty when no public text is linked."""
    if q.get('u'):
        return f'<a class="src" href="{esc(q["u"])}" rel="noopener" target="_blank">Read it online · {esc(q["ul"])}</a>'
    return '<span class="src none">No free online copy linked</span>'
def render(q, pre, here=()):
    cap = caption(q, pre)
    plain = f'— {q["a"]}, {q["w"]}' + (f', {q["l"]}' if q['l'] else '')
    copy = esc(f'“{q["t"]}”\n\n{plain}')
    src = src_link(q)
    act = f'<button class="copy" data-copy="{copy}">Copy</button><a class="share" href="{esc(q["x"])}" target="_blank" rel="noopener">Share on X</a><a class="perma" href="{pre}quote/{q["id"]}.html">Permalink</a>{src}'
    return (f'<figure class="quote" id="q-{q["id"]}" data-kw="{esc(q.get("kw", ""))}">\n<blockquote><p>{esc(q["t"])}</p></blockquote>\n'
            f'<figcaption>{cap}</figcaption>\n<div class="meta">{tags_html(q, pre, here)}</div>\n<div class="actions">{act}</div>\n</figure>')
def subline(L):
    if not L: return ''
    na = len({q['as_'] for q in L})
    return f'<p class="sub">{qs(len(L))} from {na} author' + ('' if na == 1 else 's') + '</p>'
def row(name, href, n, cur):
    """the clickable part of an outline line: name, dotted leader, count. The page you are on is bold plain text."""
    c = f'<span class="lead"></span><span class="c">{n}</span>'
    if cur: return f'<span class="r"><span class="n" aria-current="page">{esc(name)}</span>{c}</span>'
    return f'<a class="r" href="{href}"><span class="n">{esc(name)}</span>{c}</a>'
def item(depth, name, href, n, cur=False, kids=(), opened=False, det=''):
    """one outline line. With children it is a <details>: the arrow (or the line you are on) folds it, the name goes to its page."""
    cls = f'd{depth}' + (' cur' if cur else '') + (' nil' if n == 0 else '')
    r = row(name, href, n, cur)
    if not kids: return f'<li class="{cls} leaf">{r}</li>'
    return f'<li class="{cls}"><details{" class=" + chr(34) + det + chr(34) if det else ""}{" open" if opened else ""}><summary>{r}</summary><ul>{"".join(kids)}</ul></details></li>'
def outline(lines, extra=''): return f'<ul class="toc{extra}">' + ''.join(lines) + '</ul>'

# ------------------------------------------------------ drill-down pages

FIRST, CHUNK = 100, 300
def paged(key, Q_, pre, here):
    out = ''.join(render(q, pre, here) for q in Q_[:FIRST])
    rest = Q_[FIRST:]
    if not rest: return out
    base = 'topics/_more/' + key.replace(':', '-').replace('/', '__')
    chunks = [rest[i:i + CHUNK] for i in range(0, len(rest), CHUNK)]
    for i, c in enumerate(chunks):
        wr(f'{base}.{i}.html', ''.join(render(q, pre, here) for q in c))
    return out + f'<p class="more"><button type="button" class="textbtn" data-more="{pre}{base}" data-i="0" data-n="{len(chunks)}" data-left="{len(rest)}">Show more quotations ({len(rest)} more)</button></p>'

def node_page(key):
    b = [] if key.startswith('part:') else key.split('/')
    depth = 1 + max(len(b) - 1, 0)
    pre = '../' * depth                      # to site root
    tp = '../' * (depth - 1)                 # to topics/
    H = lambda k: tp + url(k)[len('topics/'):]        # link to node k from this page
    part = PARTS_BY[key[5:]] if not b else PART_OF[b[0]]
    pk = 'part:' + part['slug']
    # breadcrumb: Topics > Part > Topic > Subtopic, the page you are on is plain text, nothing trails after it
    chain = [('Topics', tp + 'index.html')]
    if b: chain.append((part['name'], H(pk)))
    if len(b) >= 2: chain.append((TOPIC[b[0]]['name'], H(b[0])))
    if len(b) == 3: chain.append((SUBT['/'.join(b[:2])]['name'], H('/'.join(b[:2]))))
    name = part['name'] if not b else TOPIC[b[0]]['name'] if len(b) == 1 else SUBT[key]['name'] if len(b) == 2 else FINE[key]['name']
    crumbs = ' › '.join(f'<a href="{u}">{esc(n)}</a>' for n, u in chain) + f' › <span class="cur">{esc(name)}</span>'
    # outline: the page you are on in bold; every line with something under it has an arrow that folds it in place
    def sub_item(tk, sb):
        sk = tk + '/' + sb['slug']; onp = key == sk or key.startswith(sk + '/')
        fk = [item(2, f['name'], H(sk + '/' + f['slug']), N(sk + '/' + f['slug']), sk + '/' + f['slug'] == key) for f in sb.get('fine', [])]
        return item(1, sb['name'], H(sk), N(sk), key == sk, fk, onp)
    if not b:
        tk_ = [item(1, t['name'], H(t['slug']), N(t['slug']), False,
                    [item(2, x['name'], H(t['slug'] + '/' + x['slug']), N(t['slug'] + '/' + x['slug'])) for x in t['subtopics']])
               for t in part['topics']]
        L = [item(0, part['name'], '', N(pk), True, tk_, True)]
    else:
        t = TOPIC[b[0]]
        L = [item(0, t['name'], H(b[0]), N(b[0]), len(b) == 1, [sub_item(b[0], x) for x in t['subtopics']], True)]
    here = {k for k in SETS if k == key or k.startswith(key + '/') or (not b and k.split('/')[0] in {t['slug'] for t in part['topics']})}
    if not b: here.discard(key)
    Q_ = SETS.get(key, [])
    desc = (' — '.join([name] + [c[0] for c in reversed(chain[1:])]) if b
            else f'{name}: ' + ', '.join(t['name'] for t in part['topics']))
    body = (f'<main class="wrap"><p class="crumbs">{crumbs}</p><h1>{esc(name)}</h1>{subline(Q_)}'
            + ('' if Q_ else '<p class="noq">No quotations filed here yet.</p>') + outline(L) + f'<p class="suggest"><a href="{pre}submit.html?topic={urllib.parse.quote(name)}">Know a quotation for this topic? Submit it for review</a></p>' + paged(key, Q_, pre, here))
    wr(url(key), head(pre, name, desc) + body + foot(pre))
PARTS_BY = {p['slug']: p for p in PARTS}
GEN = set()
for p in PARTS:
    node_page('part:' + p['slug']); GEN.add(url('part:' + p['slug']))
    for t in p['topics']:
        node_page(t['slug']); GEN.add(url(t['slug']))
        for x in t['subtopics']:
            k = t['slug'] + '/' + x['slug']
            node_page(k); GEN.add(url(k))
            for f in x.get('fine', []):
                node_page(k + '/' + f['slug']); GEN.add(url(k + '/' + f['slug']))

# ------------------------------------------------------ topics index
s = rd('topics/index.html')
body = ('<main class="wrap"><h1>Topics</h1><p class="lede">Arranged in the order of the classic Reformed systematic theologies, '
        'from Prolegomena to Last Things, with Polemics last. Every part, topic and subtopic has its own page, filled or not; '
        'a quotation filed in several places is counted once.</p>'
        '<p class="jump">' + ' <span>·</span> '.join(f'<a href="#{p["slug"]}">{esc(p["name"])}</a>' for p in PARTS) + '</p>'
        '<p class="jump"><button type="button" id="expand" class="textbtn">Expand all</button> the topics to see every subtopic</p>')
for p in PARTS:
    pk = 'part:' + p['slug']
    body += f'<h2 class="sect" id="{p["slug"]}"><a href="{p["slug"]}.html">{esc(p["name"])}</a> <span class="count">{N(pk)}</span></h2>'
    L = [item(0, t['name'], f'{t["slug"]}.html', N(t['slug']), False,
              [item(1, x['name'], f'{t["slug"]}/{x["slug"]}.html', N(t['slug'] + '/' + x['slug'])) for x in t['subtopics']], False, 'locus')
         for t in p['topics']]
    body += outline(L, ' all')
wr('topics/index.html', s[:s.index('<main')] + body + s[s.index('</main>'):]); GEN.add('topics/index.html')

# ------------------------------------------------------ authors
CORP = {'Bohemian Brethren','French Reformed Churches','Geneva translators','Particular Baptists','Reformed delegates at the Colloquy of Thorn','Synod of Debrecen','Synod of Dort','Westminster Assembly','Church of England','Church of Ireland','Scottish Reformers'}
def strip(x): return ''.join(ch for ch in unicodedata.normalize('NFD', x) if unicodedata.category(ch) != 'Mn').lower()
AUTH = collections.OrderedDict()
for q in Q: AUTH.setdefault(q['as_'], [q['a'], []])[1].append(q)
# "Last, First" form for the Authors page and the search Author filter: a rule, plus hand overrides in tools/author-names.json
INV_OVR = {k: v for k, v in json.load(open('tools/author-names.json', encoding='utf-8')).items() if not k.startswith('_')}
LOW_PART = {'de', 'du', 'des', 'la', 'le', 'van', 'von', 'der', 'den', 'ten', 'ter', 'à', 'a', 'da', 'di'}
SUFFIX = {'Jr.', 'Sr.', 'Jr', 'Sr', 'II', 'III', 'IV'}
def invert1(n):
    """one person: 'John Owen' -> 'Owen, John'; 'Wilhelmus à Brakel' -> 'Brakel, Wilhelmus à'; 'Pierre Du Moulin' -> 'Du Moulin, Pierre'"""
    w = n.split(); suf = ''
    if len(w) > 2 and w[-1] in SUFFIX: suf = ', ' + w.pop()
    if len(w) < 2: return n
    i = len(w) - 1
    while i > 1 and w[i - 1][0].isupper() and w[i - 1].lower() in LOW_PART: i -= 1   # capitalised article stays with the surname (Du Moulin, Le Blanc)
    j = i
    while j > 1 and w[j - 1] in LOW_PART: j -= 1                                         # lower-case particle goes after the given name (Brakel, Wilhelmus à)
    return ' '.join(w[i:]) + ', ' + ' '.join(w[:j] + w[j:i]) + suf
def sort_name(k):
    a = AUTH[k][0]
    if k in INV_OVR: return INV_OVR[k]
    if a in CORP or re.search(r' of [A-Z]', a): return a                                 # bodies, and "X of Place" (Athanasius of Alexandria) stay as they are
    m = re.match(r'(.+?)( & |, )(.+)$', a) if '&' in a else None                        # several authors: invert only the first
    if m: return invert1(m.group(1)) + (', ' if m.group(2) == ', ' else ' & ') + m.group(3)
    return invert1(a)
INV = {k: sort_name(k) for k in AUTH}
def skey(k): return (strip(INV[k]), k)
order = sorted(AUTH, key=skey)
# search page: author sort order, period (set by hand in tools/author-periods.json), "Last, First" name, and tradition
PER = json.load(open('tools/author-periods.json', encoding='utf-8'))
wr('assets/authors.json', json.dumps({k: [i, PER.get(k, ''), INV[k], TRAD[k]] for i, k in enumerate(order)}, ensure_ascii=False, separators=(',', ':')))
_nop = [AUTH[k][0] for k in order if k not in PER]
if _nop: print('no period set for (add to tools/author-periods.json):', '; '.join(_nop))
s = rd('authors/index.html')
letters = list(dict.fromkeys(skey(k)[0][0].upper() for k in order))
body = '<h1>Authors</h1><p class="letters">' + ''.join(f'<a href="#L{L}">{L}</a>' for L in letters) + '</p>'
for L in letters:
    body += f'<h2 id="L{L}" class="letter">{L}</h2><ul class="index">' + ''.join(
        f'<li><a href="{k}.html">{esc(INV[k])}</a> <span class="count">{len(AUTH[k][1])}</span></li>' for k in order if skey(k)[0][0].upper() == L) + '</ul>'
wr('authors/index.html', s[:s.find('<h1>Authors</h1>')] + body + s[s.find('</main>'):]); GEN.add('authors/index.html')
APT = rd('authors/ezekiel-hopkins.html')
for k in order:
    a, L = AUTH[k]; f = f'authors/{k}.html'
    works = '; '.join(f'<cite>{esc(w)}</cite>' for w in sorted({q['w'] for q in L}, key=lambda w: w.lower()))
    if os.path.exists(f) and '<main' in rd(f): src = rd(f)
    else:
        m = re.search(r'<h1>(.*?)</h1>', APT); src = APT.replace(m.group(1), esc(a))
    src = re.sub(r'<title>.*? · 5 Solas Quotes</title>', f'<title>{esc(INV[k])} · 5 Solas Quotes</title>', src, count=1)   # heading, title and crumb: "Last, First"
    groups = collections.OrderedDict((p['slug'], []) for p in PARTS)
    for q in L: groups[PART_OF[q['tags'][0].split('/')[0]]['slug']].append(q)
    main = (f'<main class="wrap"><p class="crumbs"><a href="index.html">Authors</a> › <span class="cur">{esc(INV[k])}</span></p><h1>{esc(INV[k])}</h1><p class="sub">{qs(len(L))} · <span class="trad">{esc(TRAD[k])}</span></p>'
            + ''.join(f'<h2 class="sect"><a href="../topics/{g}.html">{esc(PARTS_BY[g]["name"])}</a></h2>' + ''.join(render(q, '../') for q in G) for g, G in groups.items() if G))
    wr(f, src[:src.index('<main')] + main + src[src.index('</main>'):]); GEN.add(f)

# ------------------------------------------------------ new quote pages
QT = rd('quote/90b2694bf6.html')
for q in Q:
    f = f'quote/{q["id"]}.html'
    if os.path.exists(f): continue
    s = re.sub(r'<title>.*?</title>', f'<title>{esc(q["a"])}: {esc(q["t"][:60].replace(chr(10), " "))}… · 5 Solas Quotes</title>', QT, count=1)
    s = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{esc(q["t"][:150].replace(chr(10), " "))}">', s, count=1)
    k0 = q['tags'][0]; t0 = k0.split('/')[0]
    pool = [r for r in SETS['/'.join(k0.split('/')[:2])] if r is not q]
    if len(pool) < 4: pool += [r for r in SETS[t0] if r is not q and r not in pool]
    random.seed(q['id']); rel = random.sample(pool, min(4, len(pool)))
    i = s.find('<main class="wrap">') + len('<main class="wrap">'); j = s.find('</main>')
    s = s[:i] + render(q, '../') + ('<h2 class="sect">Related quotations</h2>' + ''.join(render(r, '../') for r in rel) if rel else '') + s[j:]
    wr(f, s); GEN.add(f)

# ------------------------------------------------------ home page
s = rd('index.html')
cards = ''.join(
    f'<a class="lcard{" pol" if p["slug"] == "polemics" else ""}" href="topics/{p["slug"]}.html"><span class="ln">{esc(p["name"])}</span>'
    f'<span class="lc">{qs(N("part:" + p["slug"]))}</span><span class="ls">{esc(", ".join(t["name"] for t in p["topics"]))}</span></a>'
    for p in PARTS)
s = re.sub(r'(<div class="cards">).*?(</div><p class="more">)', lambda m: m.group(1) + cards + m.group(2), s, count=1, flags=re.S)
top = sorted(AUTH, key=lambda k: (-len(AUTH[k][1]), skey(k)))[:12]
s = re.sub(r'(<section><h2 class="sect">Authors</h2><ul class="index compact">).*?(</ul>)', lambda m: m.group(1) + ''.join(
    f'<li><a href="authors/{k}.html">{esc(AUTH[k][0])}</a> <span class="count">{len(AUTH[k][1])}</span></li>' for k in top) + m.group(2), s, count=1, flags=re.S)
s = re.sub(r'All \d+ authors →', f'All {len(AUTH)} authors →', s)
wr('index.html', s)

# ------------------------------------------------------ redirects for old URLs
RED = json.load(open('tools/redirects.json'))
def rel(frm, to):
    return os.path.relpath(to, os.path.dirname(frm) or '.')
for old, tgt in RED.items():
    if old in GEN: continue
    if tgt.startswith('='): dest = tgt[1:]
    else:
        dest = url(tgt)
    if dest == old: continue
    r = rel(old, dest)
    wr(old, f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={r}"><link rel="canonical" href="{r}"><title>Moved</title><a href="{r}">Moved here</a>\n')

# ------------------------------------------------------ My Saved page: the page is a shell; the browser reads assets/saved.json
# (assets/saved.json is a list of {qid, cat, t, a, w, l}; the owner's search tool adds to it directly, so no rebuild is needed)
SAVED_JS = r"""<script>
(function(){
var box=document.getElementById('savedbox');
function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;')}
function fname(a){a=String(a||'').replace(/\([^)]*\)/g,'').replace(/,?\s*(ca\.|b\.|d\.|fl\.)?\s*\d{3,4}\s*[-–]?\s*\d{0,4}\??\s*$/i,'').trim();var i=a.indexOf(',');if(i<0)return a;var l=a.slice(0,i).trim(),f=a.slice(i+1).replace(/,.*$/,'').trim();return f?f+' '+l:l}
Promise.all([fetch('assets/saved.json?t='+Date.now()).then(function(r){return r.json()}),fetch('assets/authors.json').then(function(r){return r.json()}).catch(function(){return {}})]).then(function(pair){
 var L=pair[0],AU=pair[1]||{},byName={};Object.keys(AU).forEach(function(k){if(AU[k]&&AU[k][2])byName[String(AU[k][2]).toLowerCase()]=AU[k][3]||''});
 if(!L.length){box.innerHTML='<p class="noq">No saved quotations yet.</p>';return}
 var cats={},order=[];L.slice().reverse().forEach(function(q){var c=q.cat||'Uncategorized';if(!cats[c]){cats[c]=[];order.push(c)}cats[c].push(q)});
 order.sort(function(a,b){return a.toLowerCase()<b.toLowerCase()?-1:1});
 box.innerHTML='<p class="sub">'+L.length+' saved</p>'+order.map(function(c){return '<h2 class="sect">'+esc(c)+' <span class="oh">'+cats[c].length+'</span></h2>'+cats[c].map(function(q){
  var au=/unknown/i.test(q.a||'')?'':fname(q.a),wk=q.w||'',loc=q.l?', '+q.l:'';
  var plain='— '+(au?au+', ':'')+wk+loc;
  var tr=byName[String(q.a||'').toLowerCase()]||byName[String(au||'').toLowerCase()]||'';
  return '<figure class="quote"><blockquote><p>'+esc(q.t)+'</p></blockquote><figcaption>'+(au?'<span class="by"><span class="lbl">Author</span>'+esc(au)+(tr?' <span class="trad">'+esc(tr)+'</span>':'')+'</span>':'')+'<span class="wk"><span class="lbl">Work</span><cite>'+esc(wk)+'</cite>'+esc(loc)+'</span></figcaption><div class="actions"><button class="copy" data-copy="'+esc('“'+q.t+'”\n\n'+plain)+'">Copy</button></div></figure>'}).join('')}).join('');
}).catch(function(){box.innerHTML='<p class="noq">Could not load the saved quotations. Try again in a moment.</p>'});
})();
</script>"""
s = rd('submit.html')
s = re.sub(r'<title>.*?</title><meta name="description" content="[^"]*">', '<title>My Saved · 5 Solas Quotes</title><meta name="description" content="Quotations set aside for study, grouped by subject.">', s, count=1)
body = '<h1>My Saved</h1><p class="lede">Quotations set aside for study, grouped by subject. These are not part of the main topic collection.</p><div id="savedbox"><p class="noq">Loading…</p></div>' + SAVED_JS
wr('saved.html', s[:s.index('<main')] + '<main class="wrap">' + body + s[s.index('</main>'):]); GEN.add('saved.html')

# ------------------------------------------------------ every other page: tag pills + footer
FOOTER = f'{len(Q)} quotations · {len(TOPIC)} topics · {len(AUTH)} authors'
FIG = re.compile(r'(<figure class="quote" id="q-(\w+)"[^>]*>)(.*?)(</figure>)', re.S)
for f in glob.glob('**/*.html', recursive=True):
    s = rd(f)
    if 'http-equiv="refresh"' in s: continue
    o = s
    if f not in GEN:
        pre = '../' * f.count('/')
        def fix(m):
            q = BYID.get(m.group(2))
            if not q:
                am = re.search(r'authors/([^"]+)\.html', m.group(3))
                if am and TRAD.get(am.group(1)) and 'class="trad"' not in m.group(3):
                    inner = re.sub(r'(<span class="by">.*?</a>)', lambda mm: mm.group(1) + f' <span class="trad">{esc(TRAD[am.group(1)])}</span>', m.group(3), count=1, flags=re.S)
                    return m.group(1) + inner + m.group(4)
                return m.group(0)
            if f'<blockquote><p>{esc(q["t"])}</p></blockquote>' not in m.group(3): return render(q, pre).replace('\n', '', 0)   # quote text was edited: redraw this copy
            inner = re.sub(r'<div class="meta">.*?</div>', lambda _: f'<div class="meta">{tags_html(q, pre)}</div>', m.group(3), count=1, flags=re.S)
            inner = re.sub(r'<figcaption>.*?</figcaption>', lambda _: f'<figcaption>{caption(q, pre)}</figcaption>', inner, count=1, flags=re.S)
            # permalink, collection, and related copies keep the source link from u/ul
            inner = re.sub(r'<a class="src" href="[^"]*"[^>]*>.*?</a>|<span class="src none">[^<]*</span>', src_link(q), inner, count=1)
            return re.sub(r' data-pol="[^"]*"', '', m.group(1)) + inner + m.group(4)
        s = FIG.sub(fix, s)
    s = re.sub(r'\d+ quotations · \d+ topics · \d+ authors', FOOTER, s)
    # "Submit a Quote" in the nav (after Search) and in the footer, on every page (idempotent)
    if 'submit.html' not in s.split('</header>')[0]:
        s = re.sub(r'(<a href="((?:\.\./)*)search\.html">Search</a>)', lambda m: m.group(1) + f'<a href="{m.group(2)}submit.html">Submit</a>', s, count=1)
    if 'saved.html' not in s.split('</header>')[0]:
        s = re.sub(r'(<a href="((?:\.\./)*)submit\.html">Submit</a>)', lambda m: m.group(1) + f'<a href="{m.group(2)}saved.html">Saved</a>', s, count=1)
    if '<p class="small"><a href="' in s and 'submit.html' not in s.split('</main>')[-1]:
        s = re.sub(r'(<p class="small">)(<a href="((?:\.\./)*)about\.html">About</a>)', lambda m: m.group(1) + f'<a href="{m.group(3)}submit.html">Submit a quote</a> · ' + m.group(2), s, count=1)
    # Literal Word BibleTagger: links Bible references (John 3:16) with a hover popup, on every page (idempotent)
    if 'bible-tagger.js' not in s and '</body>' in s:
        s = s.replace('</body>', '<script src="https://literalword.com/bible-tagger.js" data-version="ESV"></script>\n</body>', 1)
    # collection pages: breadcrumb ends on the page you are on, no dangling arrow
    s = re.sub(r'(<p class="crumbs"><a href="index.html">Collections</a>) ›</p>(<h1>)(.*?)(</h1>)',
               lambda m: f'{m.group(1)} › <span class="cur">{m.group(3)}</span></p>{m.group(2)}{m.group(3)}{m.group(4)}', s, count=1)
    # Cache-bust CSS/JS on every build (site.js appends the same ?v= to JSON fetches)
    s = re.sub(
        r'(href|src)="((?:\.\./)*)assets/(style\.css|site\.js)(?:\?v=[^"]*)?"',
        lambda m: f'{m.group(1)}="{m.group(2)}assets/{m.group(3)}?v={ASSET_V}"', s)
    if s != o: wr(f, s)
filled = lambda ks: sum(N(k) > 0 for k in ks)
print(f'{len(Q)} quotes; filled: parts {filled(["part:" + p["slug"] for p in PARTS])}/{len(PARTS)}, topics {filled(TOPIC)}/{len(TOPIC)}, '
      f'subtopics {filled(SUBT)}/{len(SUBT)}, fine {filled(FINE)}/{len(FINE)}; all shown; files written {len(WROTE)}; asset ?v={ASSET_V}')
