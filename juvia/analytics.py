from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import FileResponse
from typing import Optional
from pathlib import Path
import os, re, json, secrets
from .core import *
from collections import Counter
import re
router=APIRouter()

@router.get('/api/analytics')
def analytics(u=Depends(admin)):
    if firestore_enabled():
        from . import firestore_store as fs
        products=fs.all_docs('products'); users=fs.all_docs('users'); reviews=fs.all_docs('reviews'); events=fs.all_docs('interactions'); sessions=fs.all_docs('tryon_sessions'); images=fs.all_docs('product_images'); jobs=fs.all_docs('scrape_jobs')
        cat={k:sum(1 for p in products if p.get('category')==k) for k in CATEGORIES}
        activity={k:sum(1 for e in events if e.get('kind')==k) for k in {e.get('kind') for e in events}}
        searches=Counter(e.get('detail','') for e in events if e.get('kind')=='search')
        views=Counter()
        for e in events:
            if e.get('kind')=='product_view':
                match=re.search(r'product:(\d+)',e.get('detail',''))
                if match: views[int(match.group(1))]+=1
        top=[{'id':p['id'],'name':p.get('name',''),'views':views[p['id']]} for p in products]
        top.sort(key=lambda p:(p['views'],p['id']),reverse=True)
        return {'storage':{'backend':'firestore','project_id':FIREBASE_PROJECT_ID,'durable':True},'users':len(users),'products':len(products),'reviews':sum(r.get('status','approved')=='approved' for r in reviews),'pending_reviews':sum(r.get('status')=='pending' for r in reviews),'pending_products':sum(not p.get('published',True) for p in products),'tryon_sessions':len(sessions),'product_images_pending':sum(i.get('status')=='pending' for i in images),'scrape_jobs':len(jobs),'products_by_category':{k:cat.get(k,0) for k in sorted(CATEGORIES)},'interactions':activity,'top_searches':[{'keyword':k,'count':v} for k,v in searches.most_common(10)],'top_products':top[:8]}
    with db() as c:
        cat={r['category']:r['n'] for r in c.execute('SELECT category,COUNT(*) n FROM products GROUP BY category')}
        activity={r['kind']:r['n'] for r in c.execute('SELECT kind,COUNT(*) n FROM interactions GROUP BY kind')}
        searches=[dict(r) for r in c.execute("SELECT detail keyword,COUNT(*) count FROM interactions WHERE kind='search' GROUP BY detail ORDER BY count DESC LIMIT 10")]
        top_products=[dict(r) for r in c.execute("SELECT p.id,p.name,COUNT(i.id) views FROM products p LEFT JOIN interactions i ON i.detail LIKE '%product:'||p.id||')%' AND i.kind='product_view' GROUP BY p.id ORDER BY views DESC LIMIT 8")]
        return {'storage':{'backend':'sqlite','project_id':None,'durable':not bool(os.getenv('VERCEL'))},'users':c.execute('SELECT COUNT(*) FROM users').fetchone()[0],'products':c.execute('SELECT COUNT(*) FROM products').fetchone()[0],'reviews':c.execute("SELECT COUNT(*) FROM reviews WHERE status='approved'").fetchone()[0],'pending_reviews':c.execute("SELECT COUNT(*) FROM reviews WHERE status='pending'").fetchone()[0],'pending_products':c.execute('SELECT COUNT(*) FROM products WHERE published=0').fetchone()[0],'tryon_sessions':c.execute('SELECT COUNT(*) FROM tryon_sessions').fetchone()[0],'product_images_pending':c.execute("SELECT COUNT(*) FROM product_images WHERE status='pending'").fetchone()[0],'scrape_jobs':c.execute('SELECT COUNT(*) FROM scrape_jobs').fetchone()[0],'products_by_category':{k:cat.get(k,0) for k in sorted(CATEGORIES)},'interactions':activity,'top_searches':searches,'top_products':top_products}

