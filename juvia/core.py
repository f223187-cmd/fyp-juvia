import os, re, json, time, hmac, hashlib, sqlite3, secrets, base64
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import HTTPException, Depends, Header
from pydantic import BaseModel, Field
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.id_token import verify_firebase_token
ROOT=Path(__file__).resolve().parent.parent
RUNTIME=Path('/tmp') if os.getenv('VERCEL') else ROOT
DB=Path(os.getenv('JUVIA_DB_PATH',str(RUNTIME/'juvia.db')))
UPLOADS=Path(os.getenv('JUVIA_UPLOADS_PATH',str(RUNTIME/'uploads'))); UPLOADS.mkdir(parents=True,exist_ok=True)
secret_value=os.getenv('JUVIA_SECRET')
if not secret_value:
    if os.getenv('VERCEL') and os.getenv('VERCEL_ENV') == 'preview':
        # Preview UI calls the production API; keep the preview's otherwise-unused API
        # runtime bootable without copying production signing or Firestore secrets.
        secret_value=secrets.token_urlsafe(48)
    elif os.getenv('VERCEL'): raise RuntimeError('Set JUVIA_SECRET in Vercel project environment variables')
    else: secret_value='local-development-secret-change-before-deploy'
SECRET=secret_value.encode()
FIREBASE_PROJECT_ID=os.getenv('FIREBASE_PROJECT_ID','juvia-b0ed2')
ADMIN_EMAIL=os.getenv('JUVIA_ADMIN_EMAIL','').strip().lower()
CATEGORIES={'watches','bracelets','rings','necklaces'}
def firestore_enabled():
    from . import firestore_store
    return firestore_store.enabled()
def db():
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def init():
    if firestore_enabled():
        from . import firestore_store as fs
        fs.initialize(); seed_demo_firestore(fs); return
    with db() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'customer', created TEXT NOT NULL, profile TEXT NOT NULL DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL CHECK(category IN ('watches','bracelets','rings','necklaces')), price REAL NOT NULL, description TEXT NOT NULL DEFAULT '', image TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '', created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE, user_id INTEGER NOT NULL REFERENCES users(id), rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5), text TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(product_id,user_id));
        CREATE TABLE IF NOT EXISTS interactions(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), kind TEXT NOT NULL, detail TEXT NOT NULL, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS assets(id INTEGER PRIMARY KEY, product_id INTEGER REFERENCES products(id) ON DELETE SET NULL, filename TEXT NOT NULL, path TEXT NOT NULL, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS product_images(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE, filename TEXT NOT NULL, path TEXT NOT NULL, angle TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending', created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tryon_sessions(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, product_id INTEGER REFERENCES products(id) ON DELETE SET NULL, size TEXT NOT NULL DEFAULT 'M', target TEXT NOT NULL DEFAULT '', started TEXT NOT NULL, ended TEXT, duration INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS recommendations(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE, product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE, reason TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(user_id,product_id));
        CREATE TABLE IF NOT EXISTS size_selections(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE, size TEXT NOT NULL CHECK(size IN ('S','M','L')), updated TEXT NOT NULL, UNIQUE(user_id,product_id));
        CREATE TABLE IF NOT EXISTS scrape_jobs(id INTEGER PRIMARY KEY, admin_id INTEGER REFERENCES users(id) ON DELETE SET NULL, url TEXT NOT NULL, category TEXT NOT NULL, status TEXT NOT NULL, product_id INTEGER REFERENCES products(id) ON DELETE SET NULL, error TEXT NOT NULL DEFAULT '', created TEXT NOT NULL);''')
        if 'profile' not in {r['name'] for r in c.execute('PRAGMA table_info(users)')}:
            c.execute("ALTER TABLE users ADD COLUMN profile TEXT NOT NULL DEFAULT '{}'")
        if 'status' not in {r['name'] for r in c.execute('PRAGMA table_info(reviews)')}:
            c.execute("ALTER TABLE reviews ADD COLUMN status TEXT NOT NULL DEFAULT 'approved'")
        c.execute("UPDATE reviews SET status='approved' WHERE status IS NULL OR status=''")
        if 'published' not in {r['name'] for r in c.execute('PRAGMA table_info(products)')}:
            c.execute('ALTER TABLE products ADD COLUMN published INTEGER NOT NULL DEFAULT 1')
        seed_demo_products(c)
DEMO_PRODUCTS=[
    # (source key, model file, name, category, price, description, legacy name)
    ('bundled-vto-watch','juvia-watch.glb','Heritage Moonphase Watch','watches',249,'Polished steel case in 36, 40 or 44 mm with a midnight moonphase dial and a cognac leather strap that adjusts to your wrist.','Watch VTO demo'),
    ('bundled-vto-bracelet','juvia-bracelet.glb','Rosé Cable Bangle','bracelets',129,'Twisted rose-gold cable bangle with a softly oval profile that sits comfortably on the wrist bone.',None),
    ('bundled-vto-ring','juvia-ring.glb','Aurora Solitaire Ring','rings',189,'Four-prong solitaire in polished yellow gold with a brilliant-cut 6 mm stone on a slim comfort-fit band.',None),
    ('bundled-vto-necklace','juvia-necklace.glb','Emerald Drop Necklace','necklaces',159,'Fine gold chain with a faceted emerald drop that rests just below the collarbone.',None),
]
# Seeded descriptions that predate S/M/L sizes; refreshed in place (admin-edited text is left alone).
OUTDATED_DESCRIPTIONS={'Polished steel case, midnight dial with moonphase sub-dial and a cognac leather strap. 42 mm, made for everyday wear.'}
def seed_demo_firestore(fs):
    for source,model,name,category,price,description,legacy in DEMO_PRODUCTS:
        if not (ROOT/'web'/'assets'/'models'/model).is_file(): continue
        product=fs.find_one('products',source=source)
        if not product:
            pid=fs.insert('products',{'name':name,'category':category,'price':price,'description':description,'image':'','source':source,'created':datetime.now(timezone.utc).isoformat(),'published':True})
        else:
            pid=product['id']
            if (legacy and product.get('name')==legacy) or product.get('description') in OUTDATED_DESCRIPTIONS:
                fs.patch('products',pid,{'name':name,'price':price,'description':description})
        if not fs.find_one('assets',product_id=pid,filename=model):
            fs.insert('assets',{'product_id':pid,'filename':model,'path':'bundled/'+model,'created':datetime.now(timezone.utc).isoformat()})
def seed_demo_products(c):
    for source,model,name,category,price,description,legacy in DEMO_PRODUCTS:
        if not (ROOT/'web'/'assets'/'models'/model).is_file(): continue
        product=c.execute('SELECT id,name FROM products WHERE source=?',(source,)).fetchone()
        if not product:
            cur=c.execute('INSERT INTO products(name,category,price,description,source,created,published) VALUES(?,?,?,?,?,?,1)',(name,category,price,description,source,datetime.now(timezone.utc).isoformat()))
            product_id=cur.lastrowid
        else:
            product_id=product['id']
            if (legacy and product['name']==legacy) or c.execute('SELECT description FROM products WHERE id=?',(product_id,)).fetchone()[0] in OUTDATED_DESCRIPTIONS:
                c.execute('UPDATE products SET name=?,price=?,description=? WHERE id=?',(name,price,description,product_id))
        if not c.execute('SELECT id FROM assets WHERE product_id=?',(product_id,)).fetchone():
            c.execute('INSERT INTO assets(product_id,filename,path,created) VALUES(?,?,?,?)',(product_id,model,'bundled/'+model,datetime.now(timezone.utc).isoformat()))
init()
def now(): return datetime.now(timezone.utc).isoformat()
def pw_hash(p,s=None):
    s=s or secrets.token_hex(16); return s+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),s.encode(),180000).hex()
def pw_ok(p,stored):
    try: s,h=stored.split(':'); return hmac.compare_digest(pw_hash(p,s).split(':')[1],h)
    except ValueError: return False
def token(uid):
    payload=base64.urlsafe_b64encode(json.dumps({'uid':uid,'exp':int(time.time())+86400}).encode()).decode().rstrip('='); sig=hmac.new(SECRET,payload.encode(),hashlib.sha256).hexdigest(); return payload+'.'+sig
def firebase_current(token_value):
    try:
        claims=verify_firebase_token(token_value,GoogleRequest(),audience=FIREBASE_PROJECT_ID)
        email=(claims.get('email') or '').strip().lower(); uid=claims.get('user_id') or claims.get('sub')
        if not email or not uid: raise ValueError('Firebase account has no email')
        name=claims.get('name') or email.split('@')[0]; role='admin' if ADMIN_EMAIL and email==ADMIN_EMAIL else 'customer'
        if firestore_enabled():
            from . import firestore_store as fs
            row=fs.find_one('users',email=email)
            if row: fs.patch('users',row['id'],{'name':name,'role':role}); user_id=row['id']
            else: user_id=fs.insert('users',{'email':email,'name':name,'password':pw_hash(secrets.token_urlsafe(32)),'role':role,'created':now(),'profile':{}})
            return {k:fs.get_doc('users',user_id)[k] for k in ('id','email','name','role')}
        with db() as c:
            row=c.execute('SELECT id FROM users WHERE email=?',(email,)).fetchone()
            if row:
                c.execute('UPDATE users SET name=?,role=? WHERE id=?',(name,role,row['id'])); user_id=row['id']
            else:
                cur=c.execute('INSERT INTO users(email,name,password,role,created) VALUES(?,?,?,?,?)',(email,name,pw_hash(secrets.token_urlsafe(32)),role,now())); user_id=cur.lastrowid
            return dict(c.execute('SELECT id,email,name,role FROM users WHERE id=?',(user_id,)).fetchone())
    except Exception: raise HTTPException(401,'Invalid or expired Firebase session')
def current(authorization:Optional[str]=Header(None)):
    parts=authorization.split() if authorization else []
    if len(parts)!=2 or parts[0].lower()!='bearer': raise HTTPException(401,'Sign in required')
    credential=parts[1]
    if credential.count('.')==2: return firebase_current(credential)
    try:
        payload,sig=credential.split('.'); expected=hmac.new(SECRET,payload.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig,expected): raise ValueError()
        d=json.loads(base64.urlsafe_b64decode(payload+'='*(-len(payload)%4)))
        if d['exp']<time.time(): raise ValueError()
        if firestore_enabled():
            from . import firestore_store as fs
            u=fs.get_doc('users',d['uid'])
            if not u: raise ValueError()
            return {k:u[k] for k in ('id','email','name','role')}
        with db() as c: u=c.execute('SELECT id,email,name,role FROM users WHERE id=?',(d['uid'],)).fetchone()
        if not u: raise ValueError()
        return dict(u)
    except Exception: raise HTTPException(401,'Invalid or expired session')
def optional_current(authorization:Optional[str]=Header(None)):
    if not authorization: return None
    try: return current(authorization)
    except HTTPException: return None
def admin(u=Depends(current)):
    if u['role']!='admin': raise HTTPException(403,'Administrator access required')
    return u
def log(u,kind,detail):
    if firestore_enabled():
        from . import firestore_store as fs
        fs.insert('interactions',{'user_id':u['id'],'kind':kind,'detail':detail[:1000],'created':now()}); return
    with db() as c: c.execute('INSERT INTO interactions(user_id,kind,detail,created) VALUES(?,?,?,?)',(u['id'],kind,detail[:1000],now()))
class Credentials(BaseModel): email:str; password:str=Field(min_length=8); name:str=''
class ProductIn(BaseModel): name:str=Field(min_length=1,max_length=180); category:str; price:float=Field(ge=0); description:str=''; image:str=''; source:str=''; published:bool=True
class ReviewIn(BaseModel): rating:int=Field(ge=1,le=5); text:str=Field(min_length=1,max_length=2000)
class ChatIn(BaseModel): message:str=Field(min_length=1,max_length=2000)
class HistoryIn(BaseModel): kind:str=Field(min_length=1,max_length=40); detail:str=Field(min_length=1,max_length=1000)
class ScrapeIn(BaseModel): urls:list[str]=Field(min_length=1,max_length=20); category:str
class ProfileIn(BaseModel): name:str=Field(min_length=1,max_length=100); preferred_size:str='M'
class TryOnIn(BaseModel): product_id:int; size:str='M'; target:str=''; duration:int=Field(default=0,ge=0,le=86400)
class ReviewStatusIn(BaseModel): status:str; cover:bool=False
def validate_category(cat):
    if cat not in CATEGORIES: raise HTTPException(422,'Category must be watches, bracelets, rings, or necklaces')
