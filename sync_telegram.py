#!/usr/bin/env python3
"""Берёт новые посты публичного Telegram-канала и добавляет их в posts.json.
Страна выбирается по хэштегу (#Украина, #Мьянма ...). Нет хэштега: «Интересное в мире»."""
import json, os, re, html, urllib.request
from datetime import datetime, timezone

CH = os.environ.get('TG_CHANNEL', 'ColapsWorldWar')
IMPORT_OLD = os.environ.get('IMPORT_OLD', '') == 'true'
SRC = os.environ.get('TG_HTML_FILE')          # для проверки без интернета
NO_DL = os.environ.get('NO_DOWNLOAD') == '1'
POSTS = 'posts.json'
WORLD = 'Интересное в мире'
UA = {'User-Agent': 'Mozilla/5.0 (compatible; WarColapsSync/1.0)'}

ALIAS = {'ukraine': 'Украина', 'israel': 'Израиль', 'yemen': 'Йемен', 'sudan': 'Судан',
         'ethiopia': 'Эфиопия', 'somalia': 'Сомали', 'drcongo': 'ДР Конго', 'congo': 'ДР Конго',
         'nigeria': 'Нигерия', 'mali': 'Мали', 'niger': 'Нигер', 'burkinafaso': 'Буркина-Фасо',
         'burkina': 'Буркина-Фасо', 'libya': 'Ливия', 'myanmar': 'Мьянма', 'burma': 'Мьянма',
         'haiti': 'Гаити', 'world': WORLD, 'мир': WORLD, 'интересное': WORLD,
         'интересноевмире': WORLD, 'другиестраны': WORLD,
         'когда': 'ДР Конго', 'конго': 'ДР Конго', 'сахель': None, 'sahel': None}


DEFAULTS = ['Украина', 'Израиль', 'Йемен', 'Судан', 'Эфиопия', 'Сомали', 'ДР Конго', 'Нигерия', 'Мали',
            'Нигер', 'Буркина-Фасо', 'Ливия', 'Мьянма', 'Гаити']


def norm(s):
    return re.sub(r'[\W_]+', '', s.lower().replace('ё', 'е'))


def fetch(url, binary=False):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
    return data if binary else data.decode('utf-8', 'replace')


def parse(page):
    out = []
    for blk in re.split(r'(?=<div class="tgme_widget_message_wrap)', page)[1:]:
        m = re.search(r'data-post="[^"/]+/(\d+)"', blk)
        if not m:
            continue
        pid = int(m.group(1))
        t = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', blk, re.S)
        text = ''
        if t:
            x = re.sub(r'<br\s*/?>', '\n', t.group(1))

            def _a(mm):
                href = html.unescape(mm.group(1))
                label = re.sub(r'<[^>]+>', '', mm.group(2)).strip()
                if not label or not href.startswith('http') or 'q=%23' in href:
                    return label
                return '[%s](%s)' % (label, href)
            x = re.sub(r'<a [^>]*?href="([^"]*)"[^>]*>(.*?)</a>', _a, x, flags=re.S)
            text = html.unescape(re.sub(r'<[^>]+>', '', x)).strip()
        d = re.search(r'<time[^>]*datetime="([^"]+)"', blk)
        photos = re.findall(r"tgme_widget_message_photo_wrap[^>]*style=\"[^\"]*background-image:url\('([^']+)'\)", blk)
        video = 'tgme_widget_message_video' in blk or 'tgme_widget_message_roundvideo' in blk
        out.append({'id': pid, 'text': text, 'date': d.group(1) if d else None,
                    'photos': photos, 'video': video})
    return out


def parse_dt(s):
    try:
        dt = datetime.fromisoformat((s or '').replace('Z', '+00:00'))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return datetime.min.replace(tzinfo=timezone.utc)


def resolve(text, names):
    found = []
    alias = {norm(k): v for k, v in ALIAS.items()}
    for tag in re.findall(r'#([\w-]+)', text):
        n = re.sub(r'(война|war)$', '', norm(tag))
        if not n:
            continue
        hit = None
        if n in alias:
            v = alias[n]
            if v is not None and (v in names or v == WORLD):
                hit = v
        else:
            exact = [c for c in names if norm(c) == n]
            if exact:
                hit = exact[0]
            else:
                best = (0, None)
                for c in names:
                    stem = norm(c)[:-1]
                    if len(stem) >= 4 and n.startswith(stem) and len(stem) > best[0]:
                        best = (len(stem), c)
                hit = best[1]
        if hit and hit not in found:
            found.append(hit)
    return found or [WORLD]


def get_msgs():
    if SRC:
        return parse(open(SRC, encoding='utf-8').read())
    base = 'https://t.me/s/' + CH
    msgs = parse(fetch(base))
    if IMPORT_OLD:                      # подгружаем более старые страницы
        for _ in range(5):
            ids = {m['id'] for m in msgs}
            if not ids:
                break
            older = [m for m in parse(fetch(base + '?before=%d' % min(ids))) if m['id'] not in ids]
            if not older:
                break
            msgs += older
    return msgs


def main():
    P = json.load(open(POSTS, encoding='utf-8')) if os.path.exists(POSTS) else {}
    before = json.dumps(P, ensure_ascii=False, sort_keys=True)
    msgs = get_msgs()
    first_run = '_tg_seen' not in P
    seen = set(P.get('_tg_seen', []))
    names = list(dict.fromkeys(DEFAULTS + [k for k in P if not k.startswith('_')] + [c.get('n') for c in P.get('_countries', []) if c.get('n')]))
    todo = [m for m in sorted(msgs, key=lambda m: m['id']) if IMPORT_OLD or m['id'] not in seen]
    if first_run and not IMPORT_OLD:
        todo = []
        print('Первый запуск: запоминаю уже существующие посты, новые будут добавляться.')
    for m in todo:
        link = 'https://t.me/%s/%d' % (CH, m['id'])
        text = m['text']
        if m['video']:
            text = (text + '\n\n' if text else '') + 'Видео смотрите в Telegram: ' + link
        media = []
        for i, url in enumerate(m['photos']):
            path = 'media/tg-%d-%d.jpg' % (m['id'], i)
            try:
                if not NO_DL:
                    os.makedirs('media', exist_ok=True)
                    open(path, 'wb').write(fetch(url, True))
                media.append({'type': 'image', 'src': path})
            except Exception as e:
                print('Фото не скачалось:', url, e)
        if not text and not media:
            continue
        post = {'id': 'tg-%d' % m['id'], 'd': m['date'], 't': text, 'm': media}
        for c in resolve(m['text'], names):
            lst = P.setdefault(c, [])
            if not any(isinstance(x, dict) and x.get('id') == post['id'] for x in lst):
                lst.append(post)
                lst.sort(key=lambda x: parse_dt(x.get('d')))
            print('Пост', m['id'], '->', c)
    allseen = sorted(seen | {m['id'] for m in msgs})
    P['_tg_seen'] = allseen[-500:]
    after = json.dumps(P, ensure_ascii=False, sort_keys=True)
    if after != before:
        json.dump(P, open(POSTS, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('posts.json обновлён')
    else:
        print('Изменений нет')


if __name__ == '__main__':
    main()
