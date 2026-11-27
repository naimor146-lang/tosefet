#!/usr/bin/env python3
"""
תוספת זמן – בניית האתר
---------------------
קורא את content/news.json ובונה את כל האתר לתיקייה dist/:
  עמוד בית, עמודי מדור, עמוד לכל כתבה, לייב, טבלאות, עמודי מידע,
  תמונות שיתוף (og), sitemap.xml, feed.xml (RSS), robots.txt.

הרצה:  python3 build.py
אחרי הרצה מעלים את התיקייה dist/ ל-Netlify.
"""
import json, os, shutil, html, re
from datetime import datetime, timedelta
from email.utils import format_datetime
from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(BASE, 'dist')
STATIC = os.path.join(BASE, 'static')
FONT = '/usr/share/fonts/truetype/google-fonts/ofl/opensans/OpenSans[wdth,wght].ttf'

SECTIONS = {
    'il': ('כדורגל ישראלי', 'חדשות הכדורגל הישראלי: ליגת העל, הליגה הלאומית והנבחרת.'),
    'eu': ('כדורגל עולמי', 'הכדורגל העולמי והקבוצות הישראליות באירופה.'),
    'basket': ('כדורסל', 'ליגת ווינר, יורוליג ו־NBA.'),
    'more': ('ענפים נוספים', 'טניס, פורמולה 1, ג׳ודו, אתלטיקה, אופניים, פוטבול ועוד: ספורטאים ישראלים והאירועים הגדולים בעולם.'),
}
NAV = [('home', 'index.html', 'ראשי'), ('il', 'il.html', 'כדורגל ישראלי'), ('eu', 'eu.html', 'כדורגל עולמי'),
       ('basket', 'basket.html', 'כדורסל'), ('more', 'more.html', 'ענפים נוספים'), ('scores', 'scores.html', 'לוחות וטבלאות'), ('teams', 'teams.html', 'קבוצות'), ('shorts', 'shorts.html', 'שורטס')]
# קבוצות ישראליות שמקבלות עמוד משלהן: slug, שם, צבע, כינויים לזיהוי בכתבות
TEAMS = [
    ('maccabi-tel-aviv', 'מכבי תל אביב', '#ffd200', ['מכבי ת"א', 'מכבי תל אביב']),
    ('hapoel-tel-aviv', 'הפועל תל אביב', '#e30613', ['הפועל ת"א', 'הפועל תל אביב']),
    ('maccabi-haifa', 'מכבי חיפה', '#00703c', ['מכבי חיפה']),
    ('hapoel-beer-sheva', 'הפועל באר שבע', '#d71920', ['הפועל באר שבע', 'באר שבע', 'הפועל ב"ש']),
    ('beitar-jerusalem', 'בית"ר ירושלים', '#f5d000', ['בית"ר ירושלים', 'בית"ר']),
    ('hapoel-jerusalem', 'הפועל ירושלים', '#e4002b', ['הפועל ירושלים']),
    ('maccabi-netanya', 'מכבי נתניה', '#ffd400', ['מכבי נתניה', 'נתניה']),
    ('maccabi-petah-tikva', 'מכבי פתח תקווה', '#0055a4', ['מכבי פתח תקווה', 'מכבי פ"ת']),
    ('hapoel-petah-tikva', 'הפועל פתח תקווה', '#0057b8', ['הפועל פתח תקווה', 'הפועל פ"ת']),
    ('hapoel-haifa', 'הפועל חיפה', '#e30613', ['הפועל חיפה']),
    ('bnei-sakhnin', 'בני סכנין', '#e30613', ['בני סכנין', 'סכנין']),
    ('ironi-kiryat-shmona', 'עירוני קריית שמונה', '#0057b8', ['קריית שמונה', 'ק"ש']),
    ('ironi-tiberias', 'עירוני טבריה', '#0057b8', ['עירוני טבריה', 'טבריה']),
    ('hapoel-ramat-gan', 'הפועל רמת גן', '#e30613', ['הפועל רמת גן']),
]

def teams_in(a):
    """אילו קבוצות ישראליות מוזכרות בכתבה (בשדה teams, בכותרת או בגוף)"""
    text = ' '.join([' '.join(a.get('teams') or []), a['title'], a['summary'], ' '.join(a['body'])])
    return [t for t in TEAMS if any(al in text for al in t[3])]

DAYS = ['שני', 'שלישי', 'רביעי', 'חמישי', 'שישי', 'שבת', 'ראשון']
HEX = re.compile(r'^#[0-9a-fA-F]{3,8}$')
PHOTO = re.compile(r'^[\w.-]+\.(jpe?g|png|webp)$')


# ---------- helpers ----------
def short_label(t, now):
    """21:25 / אתמול / שלישי / 08.11 – כמו באתרי חדשות"""
    d = (now.date() - t.date()).days
    if d <= 0: return t.strftime('%H:%M')
    if d == 1: return 'אתמול'
    if d < 7: return DAYS[t.weekday()]
    return t.strftime('%d.%m')

def full_label(t):
    return f"יום {DAYS[t.weekday()]} · {t.strftime('%d.%m.%Y')} · {t.strftime('%H:%M')}"

def check_article(a):
    for k in ('slug', 'sec', 'kicker', 'time', 'title', 'summary', 'body', 'big', 'a', 'b'):
        if not a.get(k): raise SystemExit(f'כתבה חסרה את השדה "{k}": {a.get("slug")}')
    if a['sec'] not in SECTIONS: raise SystemExit(f'מדור לא מוכר "{a["sec"]}" בכתבה {a["slug"]}')
    if not re.fullmatch(r'[a-z0-9-]+', a['slug']): raise SystemExit(f'slug לא תקין: {a["slug"]} (רק אותיות קטנות באנגלית, ספרות ומקפים)')
    for c in ('a', 'b'):
        if not HEX.match(a[c]): raise SystemExit(f'צבע לא תקין ב-{a["slug"]}: {a[c]}')
    if not PHOTO.match(a.get('photo') or ''): a['photo'] = 'court.jpg' if a['sec'] == 'basket' else 'stadium.jpg'


def short_points(a, n=3, limit=170):
    """2–3 short 'slides' of text from an article: first sentences of the body paragraphs"""
    out = []
    for para in a['body']:
        parts = re.split(r'(?<=[.!?])\s+', para.strip())
        text = ''
        for p_ in parts:
            if len(text) + len(p_) + 1 > limit and text: break
            text = (text + ' ' + p_).strip()
        if len(text) > limit: text = text[:limit].rsplit(' ', 1)[0] + '…'
        if text and text not in out: out.append(text)
        if len(out) == n: break
    return out

# ---------- share image (1200x630) ----------
def font(size, weight=800):
    f = ImageFont.truetype(FONT, size)
    try: f.set_variation_by_axes([weight, 100])
    except Exception: pass
    return f

def wrap_rtl(draw, text, f, maxw):
    lines, cur = [], ''
    for w in text.split():
        t = (cur + ' ' + w).strip()
        if draw.textlength(t, font=f, direction='rtl') <= maxw: cur = t
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    return lines

def hex_rgb(h):
    h = h.lstrip('#'); h = ''.join(c * 2 for c in h) if len(h) == 3 else h[:6]
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

def og_image(path, title, kicker, big, a, b, photo):
    W, H = 1200, 630
    img = Image.open(os.path.join(STATIC, 'img', photo)).convert('RGB')
    s = max(W / img.width, H / img.height)
    img = img.resize((int(img.width * s) + 1, int(img.height * s) + 1), Image.LANCZOS)
    img = img.crop(((img.width - W) // 2, (img.height - H) // 2, (img.width - W) // 2 + W, (img.height - H) // 2 + H))
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    shade = Image.new('RGB', (W, H), (6, 13, 13))
    grad = Image.linear_gradient('L').resize((W, H)).point(lambda v: int(120 + v * 0.53))
    img = Image.composite(shade, img, grad)
    d = ImageDraw.Draw(img)
    # club colour bars on the right edge
    d.rectangle([W - 26, 0, W, H // 2], fill=hex_rgb(b)); d.rectangle([W - 26, H // 2, W, H], fill=hex_rgb(a))
    lime = (193, 247, 85)
    # wordmark
    d.rounded_rectangle([W - 160, 40, W - 64, 104], 6, fill=lime)
    d.text((W - 112, 72), '+3', font=font(44, 800), fill=(21, 36, 24), anchor='mm')
    name = 'תוספת זמן'; fn = font(40, 800)
    d.text((W - 180 - d.textlength(name, font=fn, direction='rtl'), 50), name, font=fn, fill='white', direction='rtl')
    # big score on the left
    d.text((70, 60), big, font=font(150, 800), fill='white')
    # kicker
    fk = font(30, 800); kw = d.textlength(kicker, font=fk, direction='rtl')
    d.rounded_rectangle([W - 64 - kw - 28, 300, W - 64, 348], 4, fill=lime)
    d.text((W - 64 - 14 - kw, 306), kicker, font=fk, fill=(17, 32, 13), direction='rtl')
    # title
    ft = font(58, 800); y = 370
    for line in wrap_rtl(d, title, ft, W - 150)[:3]:
        d.text((W - 64 - d.textlength(line, font=ft, direction='rtl'), y), line, font=ft, fill='white', direction='rtl')
        y += 72
    img.save(path, 'JPEG', quality=84, optimize=True, progressive=True)


# ---------- static pages ----------
def static_pages(site):
    contact = (f'<p>לפניות, תיקונים ושיתופי פעולה: <a href="mailto:{html.escape(site["email"])}">{html.escape(site["email"])}</a> ({html.escape(site["email"])})</p>'
               if site.get('email') else '<p>פרטי הקשר יפורסמו כאן בקרוב.</p>')
    return {
        'about': ('אודות וצור קשר', 'מי אנחנו ואיך אנחנו עובדים.', f'''
<h2>מה זה תוספת זמן</h2>
<p>תוספת זמן הוא אתר חדשות ספורט ישראלי שמתעדכן כל שעה. המטרה פשוטה: לתת לכם את כל מה שקרה בכדורגל ובכדורסל, בישראל ובעולם, בקצרה ובלי לבזבז לכם זמן.</p>
<h2>איך אנחנו כותבים</h2>
<ul>
<li>אנחנו אוספים מידע ממקורות פומביים: הודעות רשמיות של קבוצות וליגות, נתוני משחקים ודיווחים בתקשורת.</li>
<li>כל ידיעה נכתבת מחדש, במילים שלנו. איננו מעתיקים כתבות ואיננו משתמשים בתמונות של אחרים.</li>
<li>כשידיעה מבוססת על דיווח בלעדי של כלי תקשורת אחר, נציין אותו כמקור.</li>
<li>תוכן שיווקי יסומן תמיד בבירור כ"תוכן שיווקי".</li>
</ul>
<h2>מדיניות תיקונים</h2>
<p>אם מצאתם טעות, נתקן אותה בהקדם ונציין בכתבה שהיא עודכנה.</p>
<h2 id="contact">צור קשר</h2>
{contact}'''),
        'advertise': ('פרסמו בתוספת זמן', 'הגיעו לאוהדי ספורט ישראלים, בכל שעה ובכל מכשיר.', f'''
<p>תוספת זמן מתעדכן כל שעה, ולכן הקוראים שלנו חוזרים שוב ושוב במהלך היום: לפני המשחק, במהלכו ואחריו. זה קהל צעיר, נאמן ומעורב, שקשה להגיע אליו בדרכים אחרות.</p>
<h2>אפשרויות פרסום</h2>
<div class="packages">
  <div class="pkg"><h3>באנר בעמוד הבית</h3><p>המקום הבולט ביותר באתר, מתחת לכותרות הראשיות.</p><span class="where">עמוד הבית וכל עמודי המדור</span></div>
  <div class="pkg"><h3>חסות על הלייב</h3><p>"הלייב בחסות" – המותג שלכם בראש עמוד התוצאות, בזמן שכולם צופים.</p><span class="where">עמוד הלייב</span></div>
  <div class="pkg"><h3>חסות על העדכון השעתי</h3><p>"העדכון מוגש על ידי" בערוץ הווטסאפ, ישר לטלפון של העוקבים.</p><span class="where">ערוץ הווטסאפ</span></div>
  <div class="pkg"><h3>כתבה בשיתוף</h3><p>כתבה שאנחנו כותבים עבורכם, מסומנת בבירור כתוכן שיווקי.</p><span class="where">האתר והרשתות</span></div>
  <div class="pkg"><h3>שורט ממותג</h3><p>סרטון של דקה בשורטס, ברילס ובטיקטוק, עם המותג שלכם.</p><span class="where">יוטיוב, אינסטגרם, טיקטוק</span></div>
  <div class="pkg"><h3>חסות מדור</h3><p>מדור שלם בחסותכם, למשל "ישראלים בעולם" או "הליגה הלאומית".</p><span class="where">עמוד המדור</span></div>
</div>
<h2>מתאים במיוחד ל</h2>
<p>ברים ומסעדות שמשדרים משחקים, חנויות ספורט, חדרי כושר, אפליקציות וחברות שרוצות להגיע לקהל צעיר.</p>
<h2>דברו איתנו</h2>
{contact}
<p>איננו מפרסמים הימורים לא חוקיים.</p>'''),
        'privacy': ('מדיניות פרטיות', 'עודכן: נובמבר 2026', '''
<p class="draft">טיוטה: מומלץ לעבור עליה עם עורך דין לפני השקת האתר, ובמיוחד לפני הוספת פרסומות או כלי מדידה.</p>
<h2>איזה מידע נאסף</h2>
<p>אין באתר הרשמה ואיננו מבקשים מכם פרטים אישיים. כשתבחרו להצטרף לערוץ הווטסאפ, ההצטרפות נעשית ישירות בווטסאפ, לפי תנאי השימוש שלה.</p>
<h2>עוגיות וכלי מדידה</h2>
<p>ייתכן שנשתמש בכלי מדידת תנועה (כמו Google Analytics) ובשירותי פרסום של צד שלישי. שירותים אלה עשויים להשתמש בעוגיות כדי למדוד שימוש ולהציג פרסומות. אפשר לחסום עוגיות בהגדרות הדפדפן.</p>
<h2>שירותים חיצוניים</h2>
<p>לוחות התוצאות מוצגים באמצעות שירותי נתונים חיצוניים (SportScore ו־API-SPORTS). השימוש בהם כפוף למדיניות הפרטיות שלהם.</p>
<h2>יצירת קשר</h2>
<p>לשאלות על פרטיות: דרך <a href="about.html#contact">עמוד יצירת הקשר</a>.</p>'''),
        'accessibility': ('הצהרת נגישות', 'אנחנו רוצים שכל אוהד יוכל להשתמש באתר.', '''
<p class="draft">טיוטה: לפני ההשקה יש להשלים את פרטי רכז הנגישות ולבדוק את האתר מול התקן הישראלי (ת"י 5568).</p>
<h2>מה עשינו</h2>
<ul>
<li>האתר בנוי בעברית מימין לשמאל, ומותאם לטלפון, לטאבלט ולמחשב.</li>
<li>אפשר לנווט בכל האתר במקלדת, ויש קישור "דילוג לתוכן" בראש כל עמוד.</li>
<li>כותרות מסודרות לפי היררכיה, וניגודיות צבעים גבוהה בין טקסט לרקע.</li>
<li>אנימציות מתבטלות אוטומטית למי שהגדיר זאת במכשיר שלו.</li>
</ul>
<h2>מה עוד לא נגיש</h2>
<p>לוחות התוצאות מגיעים משירותים חיצוניים ואינם בשליטתנו המלאה. ייתכן שחלקם לא נגישים במלואם.</p>
<h2>נתקלתם בבעיה?</h2>
<p>ספרו לנו דרך <a href="about.html#contact">עמוד יצירת הקשר</a>, ונטפל בהקדם.</p>'''),
        '404': ('העמוד לא נמצא', 'כנראה שהשופט כבר שרק לסיום.', '''
<p>העמוד שחיפשתם לא קיים או שהועבר.</p>
<p><a class="btn" href="/index.html">לעמוד הבית</a></p>'''),
    }


# ---------- build ----------
def main():
    data = json.load(open(os.path.join(BASE, 'content', 'news.json'), encoding='utf-8'))
    site = data['site']; site_url = site['url'].rstrip('/')
    now = datetime.fromisoformat(data['updated'])
    arts = data['articles']
    for a in arts:
        check_article(a)
        t = datetime.fromisoformat(a['time'])
        a['_dt'] = t; a['label'] = short_label(t, now); a['full_label'] = full_label(t)
        a['team_links'] = [{'slug': t[0], 'name': t[1], 'color': t[2]} for t in teams_in(a)]
    arts.sort(key=lambda a: a['_dt'], reverse=True)
    by_slug = {a['slug']: a for a in arts}
    shorts = []
    for a in arts[:10]:
        slides = [{'type': 'cover'}] + [{'type': 'point', 'text': t} for t in short_points(a)] + [{'type': 'end'}]
        shorts.append({'slug': a['slug'], 'title': a['title'], 'kicker': a['kicker'], 'big': a['big'], 'a': a['a'], 'b': a['b'],
                       'photo': a['photo'], 'teams': a.get('teams') or [], 'url': f"{site['url'].rstrip('/')}/a/{a['slug']}", 'slides': slides})
    shorts_json = json.dumps(shorts, ensure_ascii=False).replace('</', '<\\/')
    for s in data['shorts']:
        if not PHOTO.match(s.get('photo') or ''): s['photo'] = 'stadium.jpg'
    for m in data['strip']:
        fin = m.get('status') == 'ft'
        try: hw, aw = fin and float(m['hs']) > float(m['as']), fin and float(m['as']) > float(m['hs'])
        except ValueError: hw = aw = False
        m['hc'] = ('w' if hw else 'l') if fin else ''; m['ac'] = ('w' if aw else 'l') if fin else ''

    by_name = {}
    for t in TEAMS:
        for al in [t[1]] + t[3]: by_name.setdefault(al, t[0])
    data['table']['links'] = [by_name.get(r[0]) for r in data['table']['rows']]

    if os.path.isdir(DIST): shutil.rmtree(DIST)
    shutil.copytree(STATIC, DIST)
    for d_ in ('a', 'og', 'team'): os.makedirs(os.path.join(DIST, d_))

    env = Environment(loader=FileSystemLoader(os.path.join(BASE, 'templates')), autoescape=select_autoescape(['html']))
    from markupsafe import Markup, escape
    env.filters['br'] = lambda v: Markup(str(escape(v)).replace('&lt;br&gt;', '<br>'))
    updated_label = f"עודכן {full_label(now)}"
    common = dict(site=site, nav=NAV, strip=data['strip'], hot=data['hot'], table=data['table'],
                  fixtures=data['fixtures'], year=now.year, updated_label=updated_label)
    pages = []  # (path, lastmod) for the sitemap

    def render(tpl, out, root='', **kw):
        ctx = dict(common, root=root, show_strip=True, show_cta=True, body_class='', jsonld=None, og_type='website',
                   og_image=f'{site_url}/og/default.jpg')
        ctx.update(kw)
        ctx.setdefault('og_title', ctx['page_title'])
        html_out = env.get_template(tpl).render(**ctx)
        with open(os.path.join(DIST, out), 'w', encoding='utf-8') as f: f.write(html_out)

    og_image(os.path.join(DIST, 'og', 'default.jpg'), site['tagline'], 'חדשות ספורט', '+3', '#141414', '#c1f755', 'stadium.jpg')

    # home
    lead = by_slug.get(data['hero']['lead']) or arts[0]
    side = [by_slug[s] for s in data['hero'].get('side', []) if s in by_slug]
    org_ld = json.dumps({'@context': 'https://schema.org', '@type': 'NewsMediaOrganization', 'name': site['name'],
                         'url': site_url + '/', 'logo': f'{site_url}/favicon.svg'}, ensure_ascii=False)
    render('home.html', 'index.html', page_title=f"{site['name']} | {site['tagline']}", description=site['description'],
           canonical=site_url + '/', active='home', h1=f"{site['name']}: חדשות ספורט", heading='הכותרות',
           lead=lead, lead_tag=data['hero'].get('lead_tag'), side=side, feed=arts, feed_title='עכשיו בתוספת',
           shorts=shorts, shorts_json=shorts_json, jsonld=org_ld)
    pages.append(('', now))

    # section pages
    for key, (name, desc) in SECTIONS.items():
        items = [a for a in arts if a['sec'] == key]
        render('home.html', f'{key}.html', page_title=f"{name} | {site['name']}", description=desc,
               canonical=f'{site_url}/{key}', active=key, h1=f'{name} – {site["name"]}', heading=name,
               lead=items[0] if items else None, lead_tag=None, side=[], feed=items[1:] if items else [],
               feed_title=f'עוד ב{name}', shorts=[])
        pages.append((key, items[0]['_dt'] if items else now))

    # article pages + share images
    for a in arts:
        og_image(os.path.join(DIST, 'og', f"{a['slug']}.jpg"), a['title'], a['kicker'], a['big'], a['a'], a['b'], a['photo'])
        url = f"{site_url}/a/{a['slug']}"
        ld = json.dumps({'@context': 'https://schema.org', '@type': 'NewsArticle', 'headline': a['title'][:110],
                         'description': a['summary'], 'datePublished': a['time'], 'dateModified': a.get('modified', a['time']),
                         'image': [f"{site_url}/og/{a['slug']}.jpg"], 'inLanguage': 'he', 'articleSection': SECTIONS[a['sec']][0],
                         'author': {'@type': 'Organization', 'name': f"מערכת {site['name']}"},
                         'publisher': {'@type': 'Organization', 'name': site['name'], 'logo': {'@type': 'ImageObject', 'url': f'{site_url}/favicon.svg'}},
                         'mainEntityOfPage': url}, ensure_ascii=False)
        more = [x for x in arts if x['slug'] != a['slug']][:4]
        render('article.html', f"a/{a['slug']}.html", root='../', page_title=f"{a['title']} | {site['name']}",
               og_title=a['title'], description=a['summary'], canonical=url, active=a['sec'], og_type='article',
               og_image=f"{site_url}/og/{a['slug']}.jpg", art=a, sec_name=SECTIONS[a['sec']][0], more=more, jsonld=ld)
        pages.append((f"a/{a['slug']}", a['_dt']))

    # team pages (only teams that have stories, so Google never sees empty pages)
    team_pages = []
    for slug, name, color, _ in TEAMS:
        items = [a for a in arts if any(t['slug'] == slug for t in a['team_links'])]
        if not items: continue
        team_pages.append({'slug': slug, 'name': name, 'color': color, 'count': len(items)})
        render('home.html', f'team/{slug}.html', root='../', page_title=f"{name}: חדשות, תוצאות ועדכונים | {site['name']}",
               description=f"כל החדשות על {name}: תוצאות, העברות, פציעות ועדכונים, כל שעה בתוספת זמן.",
               canonical=f'{site_url}/team/{slug}', active='', h1=f'{name} – חדשות ועדכונים', heading=name,
               lead=items[0], lead_tag=None, side=[], feed=items[1:], feed_title=f'עוד על {name}', shorts=[])
        pages.append((f'team/{slug}', items[0]['_dt']))
    teams_html = '<div class="team-grid">' + ''.join(
        f'<a class="team-card" href="team/{t["slug"]}.html"><span class="sw" style="background:{t["color"]}"></span><b>{html.escape(t["name"])}</b><small>{t["count"]} כתבות</small></a>'
        for t in team_pages) + '</div>'
    render('page.html', 'teams.html', page_title=f"קבוצות | {site['name']}", description='עמוד לכל קבוצה: כל החדשות, התוצאות והעדכונים.',
           canonical=f'{site_url}/teams', active='teams', heading='הקבוצות', intro='בחרו קבוצה וקבלו את כל מה שקרה איתה.',
           body=teams_html, show_strip=False, show_cta=True)
    pages.append(('teams', now))

    render('shorts_page.html', 'shorts.html', page_title=f"שורטס | {site['name']}", description='כל מה שקרה בספורט בכמה שניות: שורטס מתעדכנים כל שעה.',
           canonical=f'{site_url}/shorts', active='shorts', shorts=shorts, shorts_json=shorts_json, show_strip=False)
    pages.append(('shorts', now))

    # scores + live
    render('scores.html', 'scores.html', page_title=f"לוחות וטבלאות | {site['name']}", description='לוחות משחקים, תוצאות וטבלאות: ליגת העל, גביעי אירופה, הליגות הגדולות, יורוליג ו־NBA.',
           canonical=f'{site_url}/scores', active='scores', show_strip=False)
    render('live.html', 'live.html', page_title=f"לייב | {site['name']}", description='כל משחקי הכדורגל של היום, עם תוצאות שמתעדכנות בזמן אמת.',
           canonical=f'{site_url}/live', active='live', show_strip=False, show_cta=False)
    pages += [('scores', now), ('live', now)]

    # static pages
    for key, (heading, intro, body) in static_pages(site).items():
        render('page.html', f'{key}.html', root='/' if key == '404' else '', page_title=f"{heading} | {site['name']}", description=intro, canonical=f'{site_url}/{key}',
               active='', heading=heading, intro=intro, body=body, show_strip=False, show_cta=key == 'advertise')
        if key != '404': pages.append((key, now))

    # app (PWA): manifest, icons, service worker
    for size in (192, 512):
        ic = Image.new('RGB', (size, size), (193, 247, 85)); dr = ImageDraw.Draw(ic)
        dr.text((size // 2, size // 2), '+3', font=font(int(size * 0.5), 800), fill=(21, 36, 24), anchor='mm')
        ic.save(os.path.join(DIST, f'icon-{size}.png'))
    json.dump({'name': site['name'], 'short_name': site['name'], 'description': site['description'], 'lang': 'he', 'dir': 'rtl',
               'start_url': '/', 'scope': '/', 'display': 'standalone', 'background_color': '#0b1010', 'theme_color': '#101817',
               'icons': [{'src': '/icon-192.png', 'sizes': '192x192', 'type': 'image/png'},
                         {'src': '/icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any maskable'}]},
              open(os.path.join(DIST, 'manifest.webmanifest'), 'w', encoding='utf-8'), ensure_ascii=False)
    with open(os.path.join(DIST, 'sw.js'), 'w') as f:
        f.write("// network-first: always fresh news, last copy when offline\n"
                "self.addEventListener('install',e=>self.skipWaiting());self.addEventListener('activate',e=>e.waitUntil(clients.claim()));\n"
                "self.addEventListener('fetch',e=>{if(e.request.method!=='GET'||!e.request.url.startsWith(self.location.origin))return;"
                "e.respondWith(fetch(e.request).then(r=>{const c=r.clone();caches.open('tz1').then(x=>x.put(e.request,c));return r})"
                ".catch(()=>caches.match(e.request)))});\n")

    # favicon
    with open(os.path.join(DIST, 'favicon.svg'), 'w') as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="#c1f755"/>'
                '<text x="32" y="44" text-anchor="middle" font-family="Arial,sans-serif" font-weight="900" font-style="italic" font-size="32" fill="#152418">+3</text></svg>')

    # sitemap, robots, rss
    with open(os.path.join(DIST, 'sitemap.xml'), 'w', encoding='utf-8') as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n')
        for p, t in pages: f.write(f'  <url><loc>{site_url}/{p}</loc><lastmod>{t.isoformat()}</lastmod></url>\n')
        f.write('</urlset>\n')
    with open(os.path.join(DIST, 'robots.txt'), 'w') as f:
        f.write(f'User-agent: *\nAllow: /\n\nSitemap: {site_url}/sitemap.xml\n')
    e = html.escape
    with open(os.path.join(DIST, 'feed.xml'), 'w', encoding='utf-8') as f:
        f.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>{e(site["name"])}</title><link>{site_url}/</link>'
                f'<description>{e(site["description"])}</description><language>he</language><lastBuildDate>{format_datetime(now)}</lastBuildDate>\n')
        for a in arts:
            u = f"{site_url}/a/{a['slug']}"
            f.write(f'<item><title>{e(a["title"])}</title><link>{u}</link><guid>{u}</guid><pubDate>{format_datetime(a["_dt"])}</pubDate>'
                    f'<category>{e(a["kicker"])}</category><description>{e(a["summary"])}</description></item>\n')
        f.write('</channel></rss>\n')

    print(f'נבנו {len(pages) + 1} עמודים ו-{len(arts) + 1} תמונות שיתוף בתיקייה dist/')


if __name__ == '__main__':
    main()
