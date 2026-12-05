"""Docs Tools for Family Docs (Paperless-ngx): quick upload (photos -> one PDF), emergency sheets, reminders, email sharing.
Login: Cloudflare Access (JWT verified here, same source of truth as the dashboard: /access/access.json). Requests that do not come
through the tunnel (no cf-ray header) are local to this Mac and treated as admin. Paperless is reached with the boot-admin API token
(localhost only); each feature checks who is asking before it shows or sends anything."""
import datetime, html, io, json, os, re, smtplib, ssl, threading, time, urllib.parse
from email.message import EmailMessage
import img2pdf, jwt, requests
from PIL import Image, ImageOps
from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

PL = os.environ.get("PAPERLESS_URL", "http://host.docker.internal:8304")
PUBLIC = os.environ.get("DOCS_PUBLIC_URL", "https://docs.vedas-family.com")
DATA = "/data"; ACCESS = "/access/access.json"; LOG = "/var/log/app/tools.log"
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

def log(m):
    try: open(LOG, "a").write(time.strftime("%F %T ") + m + "\n")
    except Exception: pass
def esc(x): return html.escape(str(x if x is not None else ""))

# ---------------- Paperless client ----------------
_tok = {"t": None, "at": 0}
def pl(method, path, **kw):
    if not _tok["t"] or time.time() - _tok["at"] > 3000:
        r = requests.post(PL + "/api/token/", json={"username": "boot-admin", "password": os.environ["ADMIN_BOOT_PASSWORD"]}, timeout=30); r.raise_for_status()
        _tok.update(t=r.json()["token"], at=time.time())
    h = {"Authorization": "Token " + _tok["t"], "Accept": "application/json; version=9"}; h.update(kw.pop("headers", {}))
    r = requests.request(method, PL + path, headers=h, timeout=kw.pop("timeout", 60), **kw)
    r.raise_for_status(); return r
def pl_json(method, path, **kw):
    r = pl(method, path, **kw); return r.json() if r.content else {}
def pl_all(path):
    out, url = [], path + ("&" if "?" in path else "?") + "page_size=200"
    while url:
        j = pl_json("GET", url); out += j["results"]; url = j.get("next"); url = url.split(PL.split("//")[1], 1)[-1] if url and PL in url else (url and urllib.parse.urlparse(url).path + "?" + urllib.parse.urlparse(url).query)
    return out
_meta = {"at": 0}
def meta():
    if time.time() - _meta["at"] > 60:
        _meta["tags"] = {t["name"]: t["id"] for t in pl_all("/api/tags/")}
        _meta["types"] = {t["name"]: t["id"] for t in pl_all("/api/document_types/")}
        f = {x["name"]: x for x in pl_all("/api/custom_fields/")}; _meta["fields"] = f
        _meta["users"] = {u["email"].lower(): u for u in pl_all("/api/users/") if u.get("email")}
        _meta["at"] = time.time()
    return _meta
def cfv(d, name):
    f = meta()["fields"].get(name)
    if not f: return None
    for c in d.get("custom_fields", []):
        if c["field"] == f["id"]: return c["value"]
    return None
def set_cf(d, values):
    cf = {c["field"]: c["value"] for c in d.get("custom_fields", [])}
    for name, v in values.items():
        f = meta()["fields"].get(name)
        if f and v not in (None, ""): cf[f["id"]] = v
    return [{"field": k, "value": v} for k, v in cf.items()]

# ---------------- login (Cloudflare Access) ----------------
_jwk = {}
def acc(): return json.load(open(ACCESS))
def identity(req: Request):
    if "cf-ray" not in {k.lower() for k in req.headers.keys()}:
        return {"email": "this-mac", "name": "This Mac", "admin": True, "local": True}
    a = acc(); host = req.headers.get("host", "").split(":")[0]; team = a["cf"]["team_domain"]; aud = a["cf"]["auds"].get(host)
    tok = req.headers.get("cf-access-jwt-assertion") or req.cookies.get("CF_Authorization")
    if not (aud and tok): return None
    try:
        cl = _jwk.setdefault(team, jwt.PyJWKClient(f"https://{team}/cdn-cgi/access/certs", cache_keys=True))
        c = jwt.decode(tok, cl.get_signing_key_from_jwt(tok).key, algorithms=["RS256"], audience=aud, issuer=f"https://{team}")
    except Exception as e: log("jwt rejected: " + str(e)[:80]); return None
    email = (c.get("email") or "").lower(); me = a["users"].get(email) or {}
    app_ = next((x for x in a["apps"] if x.get("host") == host), None)
    if not app_ or not (me.get("admin") or email in [e.lower() for e in app_.get("allowed", [])]): return None
    return {"email": email, "name": me.get("name") or email.split("@")[0], "admin": bool(me.get("admin")), "local": False}
def family_emails():
    a = acc(); app_ = next((x for x in a["apps"] if x["id"] == "docs-tools"), {})
    return sorted({e.lower() for e in app_.get("allowed", [])})

CSS = """:root{color-scheme:dark}*{box-sizing:border-box}body{margin:0;font:16px/1.45 system-ui,sans-serif;background:#0f1218;color:#e8edf7}
a{color:#7fb0ff}header{padding:12px 14px;border-bottom:1px solid #222a38;display:flex;gap:14px;align-items:center;flex-wrap:wrap}header b{font-size:18px}
nav{display:flex;flex-wrap:nowrap;gap:8px;width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;padding-bottom:2px}nav::-webkit-scrollbar{display:none}nav a{flex:0 0 auto;white-space:nowrap;text-decoration:none;padding:11px 15px;border-radius:10px;background:#171d29;font-size:15px;min-height:44px;display:flex;align-items:center}input[type=date]{-webkit-appearance:none;appearance:none;min-height:48px;display:block}input[type=file]{padding:10px}.top{display:flex;align-items:baseline;justify-content:space-between;gap:10px;width:100%}.who{font-size:13px;white-space:nowrap}main{max-width:760px;margin:0 auto;padding:14px}input,select,textarea,button,.btn{min-height:48px}button,.btn{width:100%;text-align:center}@media(min-width:600px){button,.btn{width:auto}}
.card{background:#171d29;border:1px solid #232c3d;border-radius:14px;padding:16px;margin:12px 0}h1{font-size:22px;margin:6px 0 12px}h2{font-size:17px;margin:0 0 8px}
label{display:block;margin:10px 0 4px;color:#9aa6bd;font-size:14px}input,select,textarea{width:100%;padding:12px;border-radius:10px;border:1px solid #2c3750;background:#0f1218;color:#e8edf7;font:inherit}
textarea{min-height:80px}button,.btn{display:inline-block;padding:13px 18px;border-radius:12px;border:0;background:#3b82f6;color:#fff;font:600 16px system-ui;text-decoration:none;cursor:pointer}
button.alt,.btn.alt{background:#232c3d}button:disabled{opacity:.5}.row{display:flex;gap:10px;flex-wrap:wrap}.row>*{flex:1}.muted{color:#8591a8;font-size:14px}.ok{color:#5fd38d}.bad{color:#f0a03c}
.thumb{display:flex;gap:10px;align-items:center;margin:6px 0}.thumb img{width:56px;height:56px;object-fit:cover;border-radius:8px}.thumb button{width:auto;min-height:40px;padding:6px 12px}.thumb span{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}.tile{display:block;text-decoration:none;color:inherit;background:#171d29;border:1px solid #232c3d;border-radius:14px;padding:18px}.tile h2{margin:0 0 6px}
table{width:100%;border-collapse:collapse}td,th{padding:8px 6px;border-bottom:1px solid #232c3d;text-align:left;vertical-align:top;font-size:15px}
@media print{header,nav,.noprint{display:none!important}body{background:#fff;color:#000}.card{background:#fff;border-color:#999}.muted{color:#444}}"""
def page(title, body, who, extra_js=""):
    nav = '<nav><a href="/">Home</a><a href="/upload">Upload</a><a href="/emergency">Emergency</a><a href="/reminders">Reminders</a><a href="/share">Share</a></nav>'
    return HTMLResponse(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)} · Family Docs Tools</title><style>{CSS}</style></head><body><header><div class="top"><b>Family Docs Tools</b><span class="muted who">{esc(who["name"])}</span></div>{nav}</header><main>{body}</main><script>{extra_js}</script></body></html>')
def denied(): return HTMLResponse("<h1>No access</h1><p>Sign in with an email that is allowed for this app.</p>", status_code=403)

@app.get("/health")
def health(): return PlainTextResponse("ok")

@app.get("/", response_class=HTMLResponse)
def home(req: Request):
    who = identity(req)
    if not who: return denied()
    return page("Home", f"""<h1>Family Docs Tools</h1><div class="tiles">
<a class="tile" href="/upload"><h2>📷 Quick upload</h2><span class="muted">Take photos or pick files. Photos become one PDF.</span></a>
<a class="tile" href="/emergency"><h2>🚑 Emergency sheets</h2><span class="muted">Blood group, allergies, medicines, contacts. Print or show on a phone.</span></a>
<a class="tile" href="/reminders"><h2>⏰ Reminders</h2><span class="muted">Expiring documents and follow-ups.</span></a>
<a class="tile" href="/share"><h2>✉️ Share by email</h2><span class="muted">Send a report or a whole treatment with the plain-language summaries.</span></a>
<a class="tile" href="{PUBLIC}" ><h2>📁 Open Family Docs</h2><span class="muted">All documents, search and notes.</span></a></div>""", who)

# ---------------- quick upload ----------------
def people_and_treatments():
    docs = pl_all("/api/documents/?fields=id,title,custom_fields,tags,created")
    people = sorted({cfv(d, "Person") for d in docs if cfv(d, "Person")}); tr = sorted({cfv(d, "Treatment") for d in docs if cfv(d, "Treatment")})
    return docs, people, tr
@app.get("/upload", response_class=HTMLResponse)
def upload_page(req: Request):
    who = identity(req)
    if not who: return denied()
    m = meta(); _, people, tr = people_and_treatments()
    types = "".join(f"<option>{esc(t)}</option>" for t in m["types"])
    body = f"""<h1>Quick upload</h1><div class="card">
<label>Who is it for?</label><input id="person" list="people" placeholder="e.g. Mom" autocomplete="off"><datalist id="people">{''.join(f'<option value="{esc(p)}">' for p in people)}</datalist>
<label>Treatment or topic (optional)</label><input id="treat" list="trs" placeholder="e.g. Diabetes follow-up" autocomplete="off"><datalist id="trs">{''.join(f'<option value="{esc(p)}">' for p in tr)}</datalist>
<label>Type</label><select id="dtype">{types}</select>
<label>Title (optional)</label><input id="title" placeholder="e.g. Blood test Nov 2026">
<label>Expiry date (optional)</label><input id="expiry" type="date"><label>Follow-up date (optional)</label><input id="follow" type="date">
<label style="display:flex;gap:10px;align-items:center;color:#e8edf7"><input id="medical" type="checkbox" style="width:auto"> Medical record (share with the whole family)</label></div>
<div class="card"><h2>Pages</h2><p class="muted">Tap “Take photo” for each page, or pick files from your phone.</p>
<div class="row"><label class="btn" style="margin:0;text-align:center">📷 Take photo<input id="cam" type="file" accept="image/*" capture="environment" hidden></label>
<label class="btn alt" style="margin:0;text-align:center">🗂 Choose files<input id="pick" type="file" multiple accept="image/*,application/pdf" hidden></label></div>
<div id="list"></div><label style="display:flex;gap:10px;align-items:center;color:#e8edf7"><input id="combine" type="checkbox" checked style="width:auto"> Combine photos into one PDF</label></div>
<button id="go" disabled style="width:100%">Upload</button><p id="msg" class="muted"></p>"""
    js = """const files=[];const $=i=>document.getElementById(i);
function draw(){const l=$('list');l.innerHTML='';files.forEach((f,i)=>{const d=document.createElement('div');d.className='thumb';const im=f.type.startsWith('image/')?'<img src="'+URL.createObjectURL(f)+'">':'<div style="width:56px;height:56px;border-radius:8px;background:#232c3d;display:grid;place-items:center">PDF</div>';
d.innerHTML=im+'<span>'+(i+1)+'. '+f.name+' ('+Math.round(f.size/1024)+' KB)</span><button class="alt" style="padding:6px 10px" data-u="'+i+'">↑</button><button class="alt" style="padding:6px 10px" data-x="'+i+'">✕</button>';l.appendChild(d)});
l.querySelectorAll('[data-x]').forEach(b=>b.onclick=()=>{files.splice(+b.dataset.x,1);draw()});l.querySelectorAll('[data-u]').forEach(b=>b.onclick=()=>{const i=+b.dataset.u;if(i>0){[files[i-1],files[i]]=[files[i],files[i-1]];draw()}});$('go').disabled=!files.length}
$('cam').onchange=e=>{for(const f of e.target.files)files.push(f);e.target.value='';draw()};$('pick').onchange=e=>{for(const f of e.target.files)files.push(f);e.target.value='';draw()};
$('go').onclick=async()=>{const fd=new FormData();for(const f of files)fd.append('files',f);for(const k of ['person','treat','dtype','title','expiry','follow'])fd.append(k,$(k).value);fd.append('medical',$('medical').checked);fd.append('combine',$('combine').checked);
$('go').disabled=true;$('msg').textContent='Uploading…';try{const r=await fetch('/api/upload',{method:'POST',body:fd});const j=await r.json();$('msg').className=r.ok?'ok':'bad';$('msg').textContent=j.message||j.error;if(r.ok){files.length=0;draw()}}catch(e){$('msg').className='bad';$('msg').textContent='Upload failed: '+e}$('go').disabled=!files.length};"""
    return page("Quick upload", body, who, js)

def to_pdf(blobs):
    jp = []
    for b in blobs:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(b))).convert("RGB"); im.thumbnail((2480, 3508))
        o = io.BytesIO(); im.save(o, "JPEG", quality=85); jp.append(o.getvalue())
    return img2pdf.convert(jp)
def finish(task_id, fields, owner_email):
    """After Paperless consumed the file: set custom fields + owner (runs in the background)."""
    for _ in range(60):
        time.sleep(3)
        try:
            t = pl_json("GET", f"/api/tasks/?task_id={task_id}")
            t = t[0] if isinstance(t, list) and t else (t.get("results") or [{}])[0] if isinstance(t, dict) else {}
            if t.get("status") == "SUCCESS" and t.get("related_document"):
                did = int(str(t["related_document"]).split(",")[0]); d = pl_json("GET", f"/api/documents/{did}/")
                body = {"custom_fields": set_cf(d, fields)}
                u = meta()["users"].get((owner_email or "").lower())
                if u: body["owner"] = u["id"]
                pl_json("PATCH", f"/api/documents/{did}/", json=body); log(f"upload filed doc {did} for {owner_email}"); return
            if t.get("status") in ("FAILURE", "REVOKED"): log(f"upload task failed {task_id}: {t.get('result')}"); return
        except Exception as e: log("finish retry: " + str(e)[:100])
@app.post("/api/upload")
async def api_upload(req: Request, files: list[UploadFile], person: str = Form(""), treat: str = Form(""), dtype: str = Form(""), title: str = Form(""),
                     expiry: str = Form(""), follow: str = Form(""), medical: str = Form("false"), combine: str = Form("true")):
    who = identity(req)
    if not who: return JSONResponse({"error": "not signed in"}, 403)
    blobs = [(f.filename or "file", f.content_type or "", await f.read()) for f in files]
    if not blobs or sum(len(b[2]) for b in blobs) > 120 * 2**20: return JSONResponse({"error": "no files, or more than 120 MB"}, 400)
    jobs = []
    imgs = [b for b in blobs if b[1].startswith("image/")]
    if combine == "true" and len(imgs) > 1 and len(imgs) == len(blobs):
        jobs.append(((title or "Scanned document") + ".pdf", "application/pdf", to_pdf([b[2] for b in blobs])))
    else: jobs = blobs
    m = meta(); is_med = medical == "true" or dtype == "Medical record"
    tags = [m["tags"]["medical"]] if is_med else []
    fields = {"Person": person.strip(), "Treatment": treat.strip(), "Expiry date": expiry, "Follow-up date": follow}
    n = 0
    for name, ct, data in jobs:
        d = {"title": (title or os.path.splitext(name)[0])[:120]}
        if dtype in m["types"]: d["document_type"] = m["types"][dtype]
        if is_med and "Medical record" in m["types"] and not dtype: d["document_type"] = m["types"]["Medical record"]
        if tags: d["tags"] = tags
        try:
            r = pl("POST", "/api/documents/post_document/", data=d, files={"document": (name, data, ct or "application/octet-stream")}, timeout=120)
            tid = r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text.strip('"')
            threading.Thread(target=finish, args=(tid, fields, who["email"]), daemon=True).start(); n += 1
        except Exception as e: log("upload failed: " + str(e)[:150]); return JSONResponse({"error": "Paperless refused the file: " + str(e)[:120]}, 502)
    log(f"{who['email']} uploaded {n} document(s)")
    return {"message": f"Uploaded {n} document{'s' if n != 1 else ''}. It is being filed (OCR takes about a minute), then it shows in Family Docs." + (" Medical records are shared with the whole family." if is_med else "")}

# ---------------- emergency sheets ----------------
EM = f"{DATA}/emergency.json"
def em_load():
    try: return json.load(open(EM))
    except Exception: return {}
def slug(n): return re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-")
FIELDS = [("blood_group", "Blood group", "input"), ("dob", "Date of birth", "input"), ("allergies", "Allergies (drugs, food, other)", "textarea"), ("conditions", "Conditions", "textarea"),
          ("medicines", "Regular medicines (name, dose, when)", "textarea"), ("doctor", "Doctor", "input"), ("doctor_phone", "Doctor phone", "input"),
          ("insurance", "Insurance (company, policy no.)", "input"), ("contacts", "Emergency contacts (name, phone)", "textarea"), ("notes", "Other notes for a doctor", "textarea")]
@app.get("/emergency", response_class=HTMLResponse)
def em_list(req: Request):
    who = identity(req)
    if not who: return denied()
    d = em_load(); _, people, _ = people_and_treatments()
    names = sorted(set([v["name"] for v in d.values()]) | set(people))
    rows = "".join(f'<tr><td><a href="/emergency/{slug(n)}?name={urllib.parse.quote(n)}">{esc(n)}</a></td><td class="muted">{"filled in" if slug(n) in d else "not filled in yet"}</td></tr>' for n in names)
    return page("Emergency sheets", f'<h1>Emergency sheets</h1><div class="card"><table>{rows or "<tr><td class=muted>No one yet. Add a person below.</td></tr>"}</table></div><div class="card"><form onsubmit="location.href=\'/emergency/\'+encodeURIComponent(this.n.value.toLowerCase().replace(/[^a-z0-9]+/g,\'-\'))+\'/edit?name=\'+encodeURIComponent(this.n.value);return false"><label>Add a person</label><div class="row"><input name="n" placeholder="Name" required><button>Add</button></div></form></div>', who)
@app.get("/emergency/{s}", response_class=HTMLResponse)
def em_view(req: Request, s: str, name: str = ""):
    who = identity(req)
    if not who: return denied()
    v = em_load().get(s)
    name = v["name"] if v else (name or s)
    docs, _, _ = people_and_treatments(); mine = [d for d in docs if (cfv(d, "Person") or "").lower() == name.lower()]
    tr = sorted({cfv(d, "Treatment") for d in mine if cfv(d, "Treatment")})
    if not v: return page(name, f'<h1>{esc(name)}</h1><p class="muted">Nothing filled in yet.</p><a class="btn" href="/emergency/{s}/edit?name={urllib.parse.quote(name)}">Fill in the emergency sheet</a>', who)
    def blk(k, label): return f'<tr><th style="width:36%">{label}</th><td>{esc(v.get(k, "")).replace(chr(10), "<br>") or "<span class=muted>not set</span>"}</td></tr>'
    body = f'<h1>🚑 {esc(name)}: emergency sheet</h1><div class="card"><table>{"".join(blk(k, l) for k, l, _ in FIELDS)}<tr><th>Ongoing treatments on file</th><td>{esc(", ".join(tr)) or "<span class=muted>none</span>"}</td></tr></table></div><p class="muted">Updated {esc(v.get("updated", ""))} by {esc(v.get("updated_by", ""))}. Not a substitute for a doctor’s records.</p><p class="noprint"><a class="btn" href="/emergency/{s}/edit?name={urllib.parse.quote(name)}">Edit</a> <button class="alt" onclick="print()">Print / save as PDF</button></p>'
    return page(name, body, who)
@app.get("/emergency/{s}/edit", response_class=HTMLResponse)
def em_edit(req: Request, s: str, name: str = ""):
    who = identity(req)
    if not who: return denied()
    v = em_load().get(s, {}); name = v.get("name") or name or s
    f = "".join(f'<label>{l}</label>' + (f'<textarea name="{k}">{esc(v.get(k, ""))}</textarea>' if t == "textarea" else f'<input name="{k}" value="{esc(v.get(k, ""))}">') for k, l, t in FIELDS)
    return page("Edit", f'<h1>Edit: {esc(name)}</h1><form class="card" method="post" action="/emergency/{s}/save"><input type="hidden" name="name" value="{esc(name)}">{f}<br><button>Save</button></form>', who)
@app.post("/emergency/{s}/save")
async def em_save(req: Request, s: str):
    who = identity(req)
    if not who: return denied()
    form = await req.form(); d = em_load()
    d[s] = {"name": str(form.get("name", s)), **{k: str(form.get(k, "")) for k, _, _ in FIELDS}, "updated": datetime.datetime.now(IST).strftime("%Y-%m-%d %H:%M"), "updated_by": who["name"]}
    json.dump(d, open(EM, "w"), indent=1); log(f"emergency sheet {s} saved by {who['email']}")
    return HTMLResponse(f'<meta http-equiv="refresh" content="0;url=/emergency/{s}">', status_code=200)

# ---------------- reminders ----------------
def due_items(days=60):
    today = datetime.datetime.now(IST).date(); out = []
    for d in pl_all("/api/documents/?fields=id,title,custom_fields,tags"):
        for fld, label in (("Expiry date", "expires"), ("Follow-up date", "follow-up")):
            v = cfv(d, fld)
            if v:
                try: dt = datetime.date.fromisoformat(v)
                except Exception: continue
                left = (dt - today).days
                if left <= days: out.append({"id": d["id"], "title": d["title"], "kind": label, "date": v, "left": left, "person": cfv(d, "Person") or ""})
    return sorted(out, key=lambda x: x["left"])
@app.get("/reminders", response_class=HTMLResponse)
def reminders(req: Request):
    who = identity(req)
    if not who: return denied()
    it = due_items(); rows = "".join(f'<tr><td>{esc(i["person"])}</td><td><a href="{PUBLIC}/documents/{i["id"]}/details">{esc(i["title"])}</a></td><td>{i["kind"]}</td><td class="{"bad" if i["left"] < 0 else ""}">{esc(i["date"])} ({"overdue " + str(-i["left"]) + " d" if i["left"] < 0 else "in " + str(i["left"]) + " d"})</td></tr>' for i in it)
    return page("Reminders", f'<h1>Reminders</h1><div class="card"><table><tr><th>Person</th><th>Document</th><th>What</th><th>When</th></tr>{rows or "<tr><td colspan=4 class=muted>Nothing due in the next 60 days.</td></tr>"}</table></div><p class="muted">Set an “Expiry date” or “Follow-up date” on any document (Quick upload, or the custom fields in Family Docs). You get a Telegram heads-up 30, 7 and 1 days before, and a weekly digest on Sundays.</p>', who)
def tg(text):
    t, c = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if t and c:
        try: requests.post(f"https://api.telegram.org/bot{t}/sendMessage", json={"chat_id": c, "text": text}, timeout=20)
        except Exception as e: log("telegram failed: " + str(e)[:80])
def reminder_job():
    state = f"{DATA}/reminder-state.json"
    while True:
        now = datetime.datetime.now(IST)
        try:
            st = json.load(open(state)) if os.path.exists(state) else {}
            if now.hour >= 8 and st.get("day") != now.strftime("%F"):
                it = due_items(35); sent = st.get("sent", {}) if st.get("day", "")[:7] == now.strftime("%F")[:7] else {}
                msgs = []
                for i in it:
                    for mark in (30, 7, 1, 0):
                        key = f"{i['id']}-{i['kind']}-{mark}"
                        if i["left"] <= mark and key not in sent and (i["left"] >= 0 or mark == 0) and not any(k.startswith(f"{i['id']}-{i['kind']}-") and int(k.rsplit("-", 1)[1]) < mark for k in sent):
                            msgs.append(f"⏰ {i['person'] or 'Document'}: {i['title']} {i['kind']} {i['date']} ({'overdue' if i['left'] < 0 else 'in ' + str(i['left']) + ' days'})"); sent[key] = 1; break
                if msgs: tg("Family Docs reminders\n" + "\n".join(msgs))
                if now.weekday() == 6:
                    wk = [i for i in due_items(45)]
                    tg("📅 Family Docs weekly digest\n" + ("\n".join(f"- {i['person'] or ''} {i['title']} {i['kind']} {i['date']} ({i['left']} d)" for i in wk) if wk else "Nothing due in the next 45 days."))
                json.dump({"day": now.strftime("%F"), "sent": sent}, open(state, "w"))
        except Exception as e: log("reminder job: " + str(e)[:120])
        time.sleep(1800)
threading.Thread(target=reminder_job, daemon=True).start()

# ---------------- share by email ----------------
def note_text(did):
    try:
        for n in pl_json("GET", f"/api/documents/{did}/notes/"):
            if str(n.get("note", "")).startswith("WHO AND WHEN"): return n["note"]
    except Exception: pass
    return ""
@app.get("/share", response_class=HTMLResponse)
def share_page(req: Request):
    who = identity(req)
    if not who: return denied()
    medical = meta()["tags"].get("medical")
    docs = [d for d in pl_all("/api/documents/?fields=id,title,custom_fields,tags,created,owner,notes") if who["admin"] or medical in d["tags"]]
    groups = {}
    for d in docs:
        k = f'{cfv(d, "Person") or "Unassigned"} — {cfv(d, "Treatment") or "General"}'; groups.setdefault(k, []).append(d)
    gh = "".join(f'<div class="card"><label style="display:flex;gap:10px;color:#e8edf7;margin:0"><input type="checkbox" class="grp" style="width:auto" data-k="{i}"><b>{esc(k)}</b></label>' + "".join(f'<label style="display:flex;gap:10px;color:#9aa6bd;margin:6px 0 0 26px"><input type="checkbox" class="doc g{i}" style="width:auto" value="{d["id"]}"> {esc(d["title"])} <span class="muted">{esc(str(d.get("created",""))[:10])}</span></label>' for d in sorted(v, key=lambda x: str(x.get("created", "")))) + '</div>' for i, (k, v) in enumerate(sorted(groups.items())))
    rec = "".join(f'<label style="display:flex;gap:10px;color:#e8edf7;margin:4px 0"><input type="checkbox" class="rc" style="width:auto" value="{esc(e)}"> {esc(e)}</label>' for e in family_emails())
    body = f"""<h1>Share by email</h1><p class="muted">Pick a treatment folder or single reports. Each email has the plain-language summary, a link (family sign in) and, if you tick it, the original files.</p>
{gh or '<div class="card muted">No shared medical records yet.</div>'}
<div class="card"><h2>Send to</h2><label style="display:flex;gap:10px;color:#e8edf7"><input type="checkbox" id="all" style="width:auto"> All family members</label>{rec}
<label>Extra email address (optional, attach only)</label><input id="extra" type="email" placeholder="someone@example.com">
<label>Your note (optional)</label><textarea id="note" placeholder="e.g. Mom's latest blood test, please read the summary."></textarea>
<label style="display:flex;gap:10px;align-items:center;color:#e8edf7"><input id="att" type="checkbox" style="width:auto"> Attach the original files (max 20 MB total)</label></div>
<button id="send" style="width:100%">Send</button><p id="msg" class="muted"></p><div class="card"><h2>Recently sent</h2>{recent_log()}</div>"""
    js = """const $=i=>document.getElementById(i);document.querySelectorAll('.grp').forEach(g=>g.onchange=()=>document.querySelectorAll('.g'+g.dataset.k).forEach(c=>c.checked=g.checked));
$('all').onchange=()=>document.querySelectorAll('.rc').forEach(c=>c.checked=$('all').checked);
$('send').onclick=async()=>{const ids=[...document.querySelectorAll('.doc:checked')].map(c=>+c.value);const to=[...document.querySelectorAll('.rc:checked')].map(c=>c.value);if($('extra').value)to.push($('extra').value);
if(!ids.length||!to.length){$('msg').className='bad';$('msg').textContent='Choose at least one report and one recipient.';return}if(!confirm('Send '+ids.length+' report(s) to '+to.length+' person(s)?'))return;$('send').disabled=true;$('msg').textContent='Sending…';
const r=await fetch('/api/share',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({ids,to,note:$('note').value,attach:$('att').checked})});const j=await r.json();$('msg').className=r.ok?'ok':'bad';$('msg').textContent=j.message||j.error;$('send').disabled=false};"""
    return page("Share", body, who, js)
def recent_log():
    try: ls = open(f"{DATA}/share-log.jsonl").read().splitlines()[-8:]
    except Exception: return '<span class="muted">Nothing sent yet.</span>'
    return "<table>" + "".join(f'<tr><td>{esc(j["at"])}</td><td>{esc(j["by"])}</td><td>{j["n"]} report(s) → {esc(", ".join(j["to"]))}{" · attached" if j["att"] else ""}</td></tr>' for j in map(json.loads, reversed(ls))) + "</table>"
@app.post("/api/share")
async def api_share(req: Request):
    who = identity(req)
    if not who: return JSONResponse({"error": "not signed in"}, 403)
    b = await req.json(); ids = [int(i) for i in b.get("ids", [])][:30]; medical = meta()["tags"].get("medical")
    known = {e.lower() for e in family_emails()}
    to = [e.strip().lower() for e in b.get("to", []) if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e.strip())][:20]
    extra = [e for e in to if e not in known]
    if extra and not b.get("attach"): return JSONResponse({"error": "People outside the family can’t open the link. Tick “Attach the original files” to send to " + ", ".join(extra)}, 400)
    docs = []
    for i in ids:
        d = pl_json("GET", f"/api/documents/{i}/")
        if not (who["admin"] or medical in d["tags"]): return JSONResponse({"error": f"You can’t share document {i}."}, 403)
        docs.append(d)
    if not docs or not to: return JSONResponse({"error": "Nothing to send."}, 400)
    atts, size = [], 0
    if b.get("attach"):
        for d in docs:
            r = pl("GET", f"/api/documents/{d['id']}/download/?original=true", timeout=120); size += len(r.content)
            atts.append((re.sub(r"[^A-Za-z0-9._ -]", "_", d["title"])[:60] + (os.path.splitext(r.headers.get("content-disposition", "").split("filename=")[-1].strip('"; '))[1] or ".pdf"), r.content))
        if size > 20 * 2**20: atts = []; skipped = True
        else: skipped = False
    else: skipped = False
    parts = []
    for d in docs:
        link = f"{PUBLIC}/documents/{d['id']}/details"; note = note_text(d["id"])
        parts.append((d, link, note))
    sent = 0
    for rcpt in to:
        m = EmailMessage(); m["From"] = f"Family Docs <{os.environ['SMTP_USER']}>"; m["To"] = rcpt; m["Reply-To"] = who["email"] if "@" in who["email"] else os.environ["SMTP_USER"]
        m["Subject"] = "Family Docs: " + (docs[0]["title"] if len(docs) == 1 else f"{len(docs)} reports shared by {who['name']}")
        txt = f"{who['name']} shared {len(docs)} report(s) with you.\n" + (f"\nNote from {who['name']}: {b['note']}\n" if b.get("note") else "") + (f"\n(The files were too large to attach, use the links.)\n" if skipped else "")
        hh = f"<p><b>{esc(who['name'])}</b> shared {len(docs)} report(s) with you.</p>" + (f"<blockquote>{esc(b['note'])}</blockquote>" if b.get("note") else "") + ("<p><i>The files were too large to attach, please use the links.</i></p>" if skipped else "")
        for d, link, note in parts:
            who_p, tr = cfv(d, "Person") or "", cfv(d, "Treatment") or ""
            txt += f"\n== {d['title']} ({who_p} {tr}) ==\nOpen: {link}\n\n{note or '(No summary yet.)'}\n"
            hh += f'<hr><h3>{esc(d["title"])}</h3><p style="color:#555">{esc(who_p)} {esc(tr)} · <a href="{link}">Open in Family Docs</a> (sign in with your email code)</p><pre style="white-space:pre-wrap;font:14px/1.5 system-ui">{esc(note or "(No summary yet.)")}</pre>'
        hh += '<hr><p style="color:#777;font-size:12px">Summaries are AI-generated to help the family understand reports. They are not medical advice. Please talk to the doctor.</p>'
        m.set_content(txt); m.add_alternative(hh, subtype="html")
        for name, data in atts:
            ct = "application/pdf" if name.lower().endswith(".pdf") else "application/octet-stream"; m.add_attachment(data, maintype=ct.split("/")[0], subtype=ct.split("/")[1], filename=name)
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=60) as s:
                s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"].replace(" ", "")); s.send_message(m)
            sent += 1
        except Exception as e: log("smtp failed: " + str(e)[:150]); return JSONResponse({"error": f"Sent to {sent} so far, then email failed: {str(e)[:100]}"}, 502)
    open(f"{DATA}/share-log.jsonl", "a").write(json.dumps({"at": datetime.datetime.now(IST).strftime("%F %H:%M"), "by": who["name"], "n": len(docs), "to": to, "att": bool(atts)}) + "\n")
    log(f"{who['email']} shared {ids} to {to} attach={bool(atts)}")
    return {"message": f"Sent to {sent} recipient(s)." + (" Files were too big to attach, links only." if skipped else "")}
