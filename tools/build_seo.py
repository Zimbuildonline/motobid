#!/usr/bin/env python3
"""Builds the search-engine pages for zimotobid.online.

Run from anywhere:  python3 tools/build_seo.py
Reads index.html (the car list) and settings.js, then writes:
  cars/<slug>.html       one page per car that is still open for bidding
  models/<slug>.html     one page per make/model we have listed (kept after the car closes)
  guides/*.html          import guides
  sitemap.xml, robots.txt
and refreshes the marked blocks inside index.html (JSON-LD, static car list, model links).
Never writes auction names or auction codes anywhere.
"""
import re, os, json, html, datetime, shutil, glob

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://zimotobid.online"
os.chdir(R)

cfg = open("settings.js").read()
FX = float(re.search(r"fx:\s*([\d.]+)", cfg).group(1))
WA = re.search(r'whatsapp:\s*"(\d+)"', cfg).group(1)
NOW = datetime.datetime.utcnow() + datetime.timedelta(hours=2)  # Harare

esc = html.escape

def usd(zar): return int(round(zar / FX))
def money(n): return "{:,}".format(int(n)).replace(",", " ")

# ---------- parse cars ----------
src = open("index.html").read()
m = re.search(r'<script type="text/plain" id="carList">(.*?)</script>', src, re.S)
cars = []
for b in re.split(r"(?m)^(?==== CAR ===$)", m.group(1)):
    if not b.startswith("=== CAR ==="): continue
    d = {}
    for line in b.splitlines()[1:]:
        mm = re.match(r"([A-Za-z /0-9]+): ?(.*)$", line)
        if mm: d[mm.group(1).strip()] = mm.group(2).strip()
    if not d.get("Ref", "").startswith("MB-") or not d.get("Photo"): continue
    try:
        closes = datetime.datetime.strptime(d["Closes"], "%Y-%m-%d %H:%M")
    except Exception:
        continue
    if closes < NOW: continue
    v = d["Vehicle"]
    ym = re.match(r"(\d{4}) (.+)", v)
    year = int(ym.group(1)); rest = ym.group(2)
    toks = rest.split()
    make = toks[0]
    if make.lower() == "mercedes-benz" or make.lower() == "land": pass
    model = toks[1] if len(toks) > 1 else ""
    if make == "Land" and model == "Rover": make, model = "Land Rover", toks[2]
    if make == "Great" and model == "Wall": make, model = "Great Wall", toks[2]
    if make == "Alfa" and model == "Romeo": make, model = "Alfa Romeo", toks[2]
    d.update(year=year, make=make, model=model, closes_dt=closes,
             bid=int(d["Open bid"]), km=int(d.get("Mileage", "0") or 0),
             retail=int(d.get("Retail value", "0") or 0))
    ref = d["Ref"]
    d["slug"] = re.sub(r"[^a-z0-9]+", "-", (v + " " + ref).lower()).strip("-")
    d["mslug"] = re.sub(r"[^a-z0-9]+", "-", (make + " " + model).lower()).strip("-")
    cars.append(d)
cars.sort(key=lambda c: c["closes_dt"])

# ---------- models (persisted so pages survive after the car closes) ----------
mfile = "tools/seo_models.json"
models = json.load(open(mfile)) if os.path.exists(mfile) else {}
for c in cars:
    models[c["mslug"]] = {"make": c["make"], "model": c["model"]}
json.dump(models, open(mfile, "w"), indent=1, sort_keys=True)

# ---------- shared page shell ----------
CSS = """
:root{--bg:#F3F5F2;--surface:#fff;--ink:#152120;--muted:#56635F;--line:#D5DBD5;--brand:#0E4D49;--plate:#EDB51E}
@media(prefers-color-scheme:dark){:root{--bg:#0E1413;--surface:#162019;--ink:#E6ECE9;--muted:#9BA8A4;--line:#29342F;--brand:#5DB1AB}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--brand)}header{background:var(--brand);color:#fff}header .w{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 16px;max-width:980px;margin:auto;flex-wrap:wrap}
header a{color:#fff;text-decoration:none;font-weight:600}.logo b{background:var(--plate);color:#152120;padding:1px 7px;border-radius:4px;margin-left:2px}
main{max-width:980px;margin:auto;padding:20px 16px 40px}h1{font-size:28px;line-height:1.2;margin:8px 0 10px}h2{font-size:21px;margin:28px 0 8px}
.crumbs{font-size:14px;color:var(--muted)}.crumbs a{color:var(--muted)}
.hero{display:grid;gap:18px}@media(min-width:760px){.hero{grid-template-columns:1.2fr 1fr}}
.hero img{width:100%;height:auto;border-radius:10px;border:1px solid var(--line)}
.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:16px}
table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:7px 4px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--muted);font-weight:500;width:42%}
.price{font-size:26px;font-weight:700}.sub{color:var(--muted);font-size:14px}
.btn{display:inline-block;padding:12px 18px;border-radius:8px;font-weight:700;text-decoration:none;margin:6px 8px 0 0}
.b1{background:var(--brand);color:#fff}.b2{background:var(--plate);color:#152120}
.grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(250px,1fr))}.grid a{text-decoration:none;color:inherit}
.grid img{width:100%;height:auto;border-radius:8px}.grid .t{font-weight:700;margin-top:6px}
ul.l{padding-left:20px}footer{max-width:980px;margin:auto;padding:0 16px 40px;color:var(--muted);font-size:14px}
"""

def shell(title, desc, canon, body, ld=None, og_img=None):
    ldj = "".join('<script type="application/ld+json">%s</script>' % json.dumps(x, ensure_ascii=False) for x in (ld or []))
    img = og_img or SITE + "/photos/share.jpg"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{SITE}{canon}">
<meta property="og:type" content="website"><meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{SITE}{canon}">
<meta property="og:image" content="{esc(img)}"><meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#0E4D49">
<style>{CSS}</style>{ldj}</head><body>
<header><div class="w"><a class="logo" href="/">ZiMoto<b>Bid</b></a>
<nav><a href="/#cars">Cars</a> &nbsp; <a href="/guides/import-car-from-south-africa-to-zimbabwe.html">Import guide</a> &nbsp; <a href="/#bid">Request a bid</a></nav></div></header>
<main>{body}</main>
<footer><p>ZiMotoBid is a buying agent based in Bulawayo, Zimbabwe. We bid for you at South African vehicle auctions and bring the car to Beitbridge border post. We are not the auction or the seller. Prices are in rand and shown in US$ at our rate (R{FX:.2f} = US$1). The final price is set by bidding on auction day. WhatsApp <a href="https://wa.me/{WA}">+{WA[:3]} {WA[3:6]} {WA[6:9]} {WA[9:]}</a>.</p></footer>
</body></html>"""

def wa(text): return "https://wa.me/%s?text=%s" % (WA, re.sub(r"[ ]", "%20", text.replace("\n", "%0A").replace("&", "and")))

def fmt_dt(dt): return dt.strftime("%a %d %b %Y, %H:%M") + " (SA time)"

def cond_label(c):
    return {"accident": "Accident-damaged (insurance write-off, repairable)", "repo": "Bank repossessed",
            "used": "Private seller, used"}.get(c.get("Condition"), c.get("Condition", ""))

def card(c):
    return (f'<a href="/cars/{c["slug"]}.html"><img loading="lazy" src="/{esc(c["Photo"])}" alt="{esc(c["Vehicle"])}">'
            f'<div class="t">{esc(c["Vehicle"])}</div>'
            f'<div class="sub">Bidding opens R{money(c["bid"])} (about US${money(usd(c["bid"]))}) · {esc(c["Location"])}</div></a>')

# ---------- clean old generated pages ----------
for d in ("cars", "models", "guides"):
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d)

# ---------- car pages ----------
for c in cars:
    v = c["Vehicle"]
    title = f"{v} for sale: buy at South African auction, import to Zimbabwe | ZiMotoBid"
    if len(title) > 70: title = f"{v}: buy in South Africa, import to Zimbabwe"
    cond_txt = {"accident": "accident-damaged", "used": "private-seller", "repo": "bank-repossessed"}.get(c["Condition"], "")
    desc = (f"{v}, {cond_txt}, {c['Location']}. Bidding opens at R{money(c['bid'])} (about US${money(usd(c['bid']))}). "
            f"We bid for you and deliver to Beitbridge. Closes {c['closes_dt'].strftime('%d %b')}.")
    canon = f"/cars/{c['slug']}.html"
    img = f"{SITE}/{c['Photo']}"
    ld = [{
        "@context": "https://schema.org", "@type": "Car", "name": v, "image": img,
        "brand": {"@type": "Brand", "name": c["make"]}, "model": c["model"],
        "vehicleModelDate": str(c["year"]), "color": c.get("Colour", ""),
        "mileageFromOdometer": {"@type": "QuantitativeValue", "value": c["km"], "unitCode": "KMT"},
        "itemCondition": "https://schema.org/UsedCondition",
        "offers": {"@type": "Offer", "url": SITE + canon, "priceCurrency": "ZAR", "price": c["bid"],
                   "availability": "https://schema.org/InStock",
                   "priceValidUntil": c["closes_dt"].strftime("%Y-%m-%d"),
                   "seller": {"@type": "Organization", "name": "ZiMotoBid", "url": SITE}}},
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "ZiMotoBid", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": f"{c['make']} {c['model']}", "item": f"{SITE}/models/{c['mslug']}.html"},
            {"@type": "ListItem", "position": 3, "name": v, "item": SITE + canon}]}]
    msg = f"Hi ZiMotoBid, I want to bid on {c['Ref']} ({v}) listed at R{money(c['bid'])}. Please send me the details and the deposit steps."
    rows = [("Reference", c["Ref"]), ("Year", c["year"]), ("Opening bid", f"R{money(c['bid'])} (about US${money(usd(c['bid']))})"),
            ("Estimated retail value", f"R{money(c['retail'])}" if c["retail"] else "n/a"),
            ("Mileage", f"{money(c['km'])} km" if c["km"] else "n/a"), ("Fuel / gearbox", c.get("Fuel / gearbox", "")),
            ("Engine", c.get("Engine", "")), ("Colour", c.get("Colour", "")), ("Condition", cond_label(c)),
            ("Damage", c.get("Damage", "")), ("Car is in", c["Location"] + ", South Africa"),
            ("Bidding closes", fmt_dt(c["closes_dt"]))]
    trs = "".join(f"<tr><th>{esc(str(a))}</th><td>{esc(str(b))}</td></tr>" for a, b in rows if b != "")
    same = [x for x in cars if x["mslug"] == c["mslug"] and x is not c][:3]
    rel = ('<h2>More %s %s on auction</h2><div class="grid">%s</div>' % (esc(c["make"]), esc(c["model"]), "".join(card(x) for x in same))) if same else ""
    body = f"""<p class="crumbs"><a href="/">Home</a> › <a href="/models/{c['mslug']}.html">{esc(c['make'])} {esc(c['model'])}</a> › {esc(c['Ref'])}</p>
<h1>{esc(v)}: buy at a South African auction and import to Zimbabwe</h1>
<div class="hero"><img src="/{esc(c['Photo'])}" alt="{esc(v)}, {esc(c['Colour'])}, in {esc(c['Location'])}" width="900" height="600">
<div class="card"><div class="price">R{money(c['bid'])} <span class="sub">about US${money(usd(c['bid']))}</span></div>
<p class="sub">Bidding opens at this price. The final price is set by bidding on auction day, and we only bid up to the maximum you set.</p>
<a class="btn b2" href="{wa(msg)}">Bid for me on WhatsApp</a><a class="btn b1" href="/#bid">Request a bid online</a>
<p class="sub">Closes {esc(fmt_dt(c['closes_dt']))}. Send your request before then.</p></div></div>
<h2>Vehicle details</h2><div class="card"><table>{trs}</table></div>
<p>{esc(c.get('Notes',''))}</p>
<h2>How we get this {esc(c['make'])} {esc(c['model'])} to you</h2>
<ol class="l"><li>You pay a refundable deposit and set your maximum bid.</li>
<li>We bid for you at the South African auction as your declared agent, with your signed letter of authority.</li>
<li>If we win, you pay the balance within 48 hours. We collect the car and bring it to Beitbridge border post.</li>
<li>You clear it with ZIMRA at the border (we can introduce a clearing agent) and drive or tow it home to Bulawayo, Harare or anywhere in Zimbabwe.</li></ol>
<p>Want to know the full price in US$ with duty and transport? Use our <a href="/#calc">landed cost calculator</a>, and read the <a href="/guides/import-car-from-south-africa-to-zimbabwe.html">import guide</a>.</p>
<p class="sub">Damage notes come from the auction's report and our own viewing where the yard allows. Hidden damage is possible on any auction car. Sold as is, with no warranty.</p>
{rel}"""
    open(f"cars{os.sep}{c['slug']}.html", "w").write(shell(title, desc, canon, body, ld, img))

# ---------- model pages ----------
def model_page(slug, mk, md):
    live = [c for c in cars if c["mslug"] == slug]
    name = f"{mk} {md}"
    title = f"{name} for sale in South Africa, delivered to Zimbabwe | ZiMotoBid"
    desc = (f"Buy a {name} at South African auction prices and import it to Zimbabwe. "
            f"{len(live)} on auction now. We bid for you and deliver to Beitbridge. Pay in US$." if live else
            f"Looking for a {name}? We watch South African auctions and bid for you, then deliver to Beitbridge. Pay in US$.")
    canon = f"/models/{slug}.html"
    msg = f"Hi ZiMotoBid, please find me a {name} at the South African auctions. My budget is US$ ____ and I want it in ____."
    listing = ('<div class="grid">%s</div>' % "".join(card(x) for x in live)) if live else \
        f"<p>We have no {esc(name)} on auction this minute, but new cars go up every week. Tell us your year range and budget and we message you when one comes up.</p>"
    ld = [{"@context": "https://schema.org", "@type": "ItemList", "name": f"{name} on auction in South Africa",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{SITE}/cars/{x['slug']}.html", "name": x["Vehicle"]} for i, x in enumerate(live)]}] if live else None
    body = f"""<p class="crumbs"><a href="/">Home</a> › {esc(name)}</p>
<h1>{esc(name)} for sale in South Africa, delivered to Zimbabwe</h1>
<p>Cars at South African auctions sell well below dealer prices, and a {esc(name)} is no exception. ZiMotoBid is a registered bidder in South Africa. We bid for you, collect the car, and bring it to Beitbridge border post, and you pay us in US$.</p>
<a class="btn b2" href="{wa(msg)}">Find me a {esc(name)}</a><a class="btn b1" href="/#bid">Request a bid</a>
<h2>{esc(name)} on auction now</h2>{listing}
<h2>Buying a {esc(name)} through us: what to know</h2>
<ul class="l"><li>We only list vehicles that can be imported into Zimbabwe (the 10-year rule applies to private used cars).</li>
<li>Most auction cars have accident damage. That is why they cost less. Each listing shows the damage, and you choose whether we repair it in South Africa, you repair it at home, or you import it as it is.</li>
<li>Our fee is 5% of the auction total, shown as its own line in the <a href="/#calc">cost calculator</a>. Duty, VAT and clearing at the border are paid by you.</li></ul>
<p>New to importing? Read <a href="/guides/import-car-from-south-africa-to-zimbabwe.html">how to import a car from South Africa to Zimbabwe</a> and <a href="/guides/buy-cars-at-south-african-auctions.html">how to buy at South African auctions from Zimbabwe</a>.</p>"""
    open(f"models{os.sep}{slug}.html", "w").write(shell(title, desc, canon, body, ld, (SITE + "/" + live[0]["Photo"]) if live else None))

for slug, mm in models.items():
    model_page(slug, mm["make"], mm["model"])

# ---------- guides ----------
G1 = ("import-car-from-south-africa-to-zimbabwe", "How to import a car from South Africa to Zimbabwe (2026 guide)",
      "Step by step: buy a car in South Africa, get it to Beitbridge, and clear it with ZIMRA. The 10-year rule, duty, costs and what ZiMotoBid does for you.")
G2 = ("buy-cars-at-south-african-auctions", "Buying cars at South African auctions from Zimbabwe",
      "You can't register as a bidder from Zimbabwe, but a buying agent can bid for you. How it works, what it costs, and what to watch for.")
gbody1 = """<p class="crumbs"><a href="/">Home</a> › Import guide</p>
<h1>How to import a car from South Africa to Zimbabwe</h1>
<p>Thousands of Zimbabweans buy cars in South Africa because prices are lower and the choice is much bigger. This guide covers the steps from choosing the car to driving it home. Figures such as duty are estimates, so check current rates with ZIMRA or a clearing agent before you commit.</p>
<h2>1. Check the car can be imported</h2>
<p>Private used vehicles older than 10 years from the year of manufacture cannot be imported into Zimbabwe. Vehicles over 3 tonnes (trucks) are not affected by this limit. Check the model year first. We only list cars that will clear.</p>
<h2>2. Choose where to buy: dealer, private seller or auction</h2>
<p>South African auctions sell insurance write-offs, bank repossessions and private cars, usually well below retail. Many auction cars have accident damage that can be repaired. They are sold as is, so you need someone who knows what to look for. See <a href="/guides/buy-cars-at-south-african-auctions.html">buying at South African auctions</a>.</p>
<h2>3. Get the car to Beitbridge</h2>
<p>The car is collected from the yard, brought to Johannesburg and then driven or trucked to Beitbridge border post. Transport from Johannesburg to Beitbridge costs about R9 500 for small cars. We handle the auction invoice and South African export papers.</p>
<h2>4. Clear it with ZIMRA</h2>
<p>At the border you pay customs duty on the car's cost plus transport and insurance to the border (the CIF value), surtax on older cars, and 15% VAT on top. You can clear the car yourself or use a clearing agent, who typically charges around US$150. Our <a href="/#calc">landed cost calculator</a> estimates all of this in US$.</p>
<h2>5. Register and drive it home</h2>
<p>After clearing you register the car in Zimbabwe. If it was accident-damaged you can repair it at home or have it repaired in South Africa before it crosses. Delivery from Beitbridge to Bulawayo, Harare, Masvingo, Gweru, Mutare and other towns is quoted per car.</p>
<h2>How ZiMotoBid helps</h2>
<p>We are a buying agent in Bulawayo. We bid for you at South African auctions under your signed authority, collect the car and bring it to Beitbridge. You pay in US$, with a refundable deposit before we bid and a 5% sourcing fee only if we win.</p>
<a class="btn b2" href="/#cars">See cars on auction now</a><a class="btn b1" href="/#bid">Request a bid</a>"""
gbody2 = """<p class="crumbs"><a href="/">Home</a> › Buying at South African auctions</p>
<h1>Buying cars at South African auctions from Zimbabwe</h1>
<p>South African vehicle auctions are open to the public, but to bid you must register with South African documents and pay from a South African bank account. That is why most Zimbabweans use a buying agent.</p>
<h2>How a buying agent works</h2>
<p>The agent registers and bids for you as your declared agent. South African auction rules say anyone bidding for another person must declare it and hold a signed letter of authority, and we send you one before every auction. You set a maximum and we never bid above it.</p>
<h2>What the cars are</h2>
<ul class="l"><li><b>Insurance cars</b>: accident-damaged vehicles the insurer sells. Usually the cheapest, often repairable.</li>
<li><b>Bank repossessions</b>: little or no damage, higher prices.</li>
<li><b>Private sellers</b>: used cars sold by their owners, sometimes with high mileage.</li></ul>
<h2>What it costs</h2>
<p>You pay the winning bid plus the auction's handling and admin fees, buyer's premium and 15% VAT, then our 5% sourcing fee, transport to Beitbridge, and duty and VAT at the border. Our <a href="/#calc">calculator</a> shows every line in US$.</p>
<h2>Risks to know</h2>
<p>Auction cars are sold as is with no warranty, and hidden damage is possible. Each of our listings shows the damage seen in the photo and the auction's report. If you win and don't pay the balance within 48 hours, the deposit is forfeited, so only set a maximum you can pay.</p>
<p>Not sure which car to pick? <a href="/#bid">Choose "Find me a car"</a> and tell us the make, model, year range and budget.</p>
<a class="btn b2" href="/#cars">See cars on auction now</a><a class="btn b1" href="/guides/import-car-from-south-africa-to-zimbabwe.html">Import guide</a>"""
for (slug, title, desc), body in ((G1, gbody1), (G2, gbody2)):
    open(f"guides{os.sep}{slug}.html", "w").write(shell(title + " | ZiMotoBid", desc, f"/guides/{slug}.html", body,
        [{"@context": "https://schema.org", "@type": "Article", "headline": title, "description": desc,
          "author": {"@type": "Organization", "name": "ZiMotoBid"}, "publisher": {"@type": "Organization", "name": "ZiMotoBid"},
          "dateModified": NOW.strftime("%Y-%m-%d"), "mainEntityOfPage": f"{SITE}/guides/{slug}.html"}]))

# ---------- sitemap + robots ----------
today = NOW.strftime("%Y-%m-%d")
urls = [("/", "daily", "1.0")] + [(f"/guides/{g[0]}.html", "monthly", "0.7") for g in (G1, G2)] + \
       [(f"/models/{s}.html", "daily", "0.8") for s in sorted(models)] + [(f"/cars/{c['slug']}.html", "daily", "0.6") for c in cars]
open("sitemap.xml", "w").write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    "".join(f"<url><loc>{SITE}{u}</loc><lastmod>{today}</lastmod><changefreq>{f}</changefreq><priority>{p}</priority></url>\n" for u, f, p in urls) + "</urlset>\n")
open("robots.txt", "w").write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")

# ---------- refresh marked blocks in index.html ----------
faqs = re.findall(r"<details[^>]*><summary>(.*?)</summary><p>(.*?)</p></details>", src, re.S)
faq_ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
    {"@type": "Question", "name": html.unescape(q), "acceptedAnswer": {"@type": "Answer", "text": html.unescape(re.sub(r"<[^>]+>", "", a))}} for q, a in faqs]}
biz_ld = {"@context": "https://schema.org", "@type": "ProfessionalService", "name": "ZiMotoBid", "url": SITE + "/",
          "image": SITE + "/photos/share.jpg", "telephone": "+" + WA, "priceRange": "$$",
          "description": "Buying agent that bids for Zimbabweans at South African vehicle auctions and delivers cars to Beitbridge border post.",
          "address": {"@type": "PostalAddress", "addressLocality": "Bulawayo", "addressCountry": "ZW"},
          "areaServed": [{"@type": "Country", "name": "Zimbabwe"}, {"@type": "Country", "name": "South Africa"}],
          "sameAs": []}
site_ld = {"@context": "https://schema.org", "@type": "WebSite", "name": "ZiMotoBid", "url": SITE + "/"}
list_ld = {"@context": "https://schema.org", "@type": "ItemList", "name": "Cars on auction in South Africa",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{SITE}/cars/{c['slug']}.html", "name": c["Vehicle"]} for i, c in enumerate(cars)]}
ld_block = "".join('<script type="application/ld+json">%s</script>' % json.dumps(x, ensure_ascii=False) for x in (biz_ld, site_ld, faq_ld, list_ld))

grid_html = "".join(f'<article class="seo-car">{card(c)}</article>' for c in cars)
mlinks = " ".join(f'<a href="/models/{s}.html">{esc(m["make"])} {esc(m["model"])}</a>' for s, m in sorted(models.items(), key=lambda kv: kv[1]["make"] + kv[1]["model"]))
models_html = (f'<section class="wrap" id="models"><div class="sec-head"><div><h2>Cars by make and model</h2>'
               f'<p class="fine" style="margin-top:6px">Looking for a specific car in South Africa or Zimbabwe? Pick the model to see what is on auction.</p></div></div>'
               f'<p style="line-height:2.2;display:flex;flex-wrap:wrap;gap:6px 14px">{mlinks}</p>'
               f'<p class="fine"><a href="/guides/import-car-from-south-africa-to-zimbabwe.html">How to import a car from South Africa to Zimbabwe</a> · '
               f'<a href="/guides/buy-cars-at-south-african-auctions.html">Buying at South African auctions from Zimbabwe</a></p></section>')

head_extra = ('<title>Buy Cars in South Africa &amp; Import to Zimbabwe | ZiMotoBid</title>\n'
              '<meta name="description" content="Cheap cars from South African auctions, bid for you and delivered to Beitbridge. Kwid, Triber, Polo, Sandero and more. Pay in US$. Bulawayo buying agent.">')

def sub_block(text, name, content):
    pat = re.compile(r"<!--%s:START-->.*?<!--%s:END-->" % (name, name), re.S)
    new = "<!--%s:START-->%s<!--%s:END-->" % (name, content, name)
    if pat.search(text): return pat.sub(lambda _: new, text)
    return None

t = src
if "<!--LD:START-->" not in t:
    t = t.replace("<title>ZiMotoBid</title>", "<!--HEAD:START--><!--HEAD:END--><!--LD:START--><!--LD:END-->", 1)
    t = t.replace('<div class="grid" id="grid"></div>', '<div class="grid" id="grid"><!--GRID:START--><!--GRID:END--></div>', 1)
    t = t.replace('  <section class="wrap" id="bid">', '  <!--MODELS:START--><!--MODELS:END-->\n  <section class="wrap" id="bid">', 1)
t = sub_block(t, "HEAD", head_extra)
t = sub_block(t, "LD", ld_block)
t = sub_block(t, "GRID", grid_html)
t = sub_block(t, "MODELS", models_html)
# remove the old short description (the HEAD block carries the new one)
t = t.replace('<meta name="description" content="We bid for you at South African vehicle auctions and bring the car to Beitbridge border post.">\n', "", 1)
open("index.html", "w").write(t)
print("cars", len(cars), "models", len(models), "pages ok")
