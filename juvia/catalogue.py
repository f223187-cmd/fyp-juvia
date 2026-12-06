from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import FileResponse
from typing import Optional
from pathlib import Path
import os, re, json, secrets
from .core import *
router=APIRouter()

@router.get('/api/products')
def products(category:Optional[str]=None,q:Optional[str]=None,u=Depends(optional_current)):
    if category: validate_category(category)
    if firestore_enabled():
        from . import firestore_store as fs
        query=(q or '').strip().lower(); products=fs.all_docs('products'); assets=fs.all_docs('assets'); reviews=fs.all_docs('reviews')
        published=[p for p in products if p.get('published',True) and (not category or p.get('category')==category) and (not query or query in (p.get('name','')+' '+p.get('description','')).lower())]
        for p in published:
            linked=[a for a in assets if a.get('product_id')==p['id'] and a.get('filename','').lower().endswith('.glb')]
            visible=[r for r in reviews if r.get('product_id')==p['id'] and r.get('status','approved')=='approved']
            ratings=[int(r.get('rating',0)) for r in visible]
            p.update(has_3d_asset=bool(linked),asset_url='/uploads/'+Path(linked[-1]['path']).name if linked else '',avg_rating=round(sum(ratings)/len(ratings),1) if ratings else None,review_count=len(ratings))
        published.sort(key=lambda p:p['id'],reverse=True)
        if u and query: fs.insert('interactions',{'user_id':u['id'],'kind':'search','detail':query[:200],'created':now()})
        return published
    sql=("SELECT p.*, EXISTS(SELECT 1 FROM assets a WHERE a.product_id=p.id AND lower(a.filename) LIKE '%.glb') AS has_3d_asset,"
         " (SELECT a.path FROM assets a WHERE a.product_id=p.id AND lower(a.filename) LIKE '%.glb' ORDER BY a.id DESC LIMIT 1) AS asset_path,"
         " (SELECT ROUND(AVG(r.rating),1) FROM reviews r WHERE r.product_id=p.id AND r.status='approved') AS avg_rating,"
         " (SELECT COUNT(*) FROM reviews r WHERE r.product_id=p.id AND r.status='approved') AS review_count FROM products p"); args=[]; clauses=['p.published=1']
    if category: clauses.append('p.category=?'); args.append(category)
    if q: clauses.append('(p.name LIKE ? OR p.description LIKE ?)'); args.extend([f'%{q}%',f'%{q}%'])
    if clauses: sql+=' WHERE '+' AND '.join(clauses)
    sql+=' ORDER BY p.id DESC'
    with db() as c:
        rows=[dict(r) for r in c.execute(sql,args)]
        if u and q and q.strip(): c.execute("INSERT INTO interactions(user_id,kind,detail,created) VALUES(?,'search',?,?)",(u['id'],q.strip()[:200],now()))
    for r in rows:
        path=r.pop('asset_path',None); r['asset_url']='/uploads/'+Path(path).name if path else ''
    return rows

@router.get('/api/recommendations')
def recommendations(u=Depends(optional_current)):
    if firestore_enabled():
        from . import firestore_store as fs
        items=[p for p in fs.all_docs('products') if p.get('published',True)]; reviews=fs.all_docs('reviews'); assets=fs.all_docs('assets')
        categories=[]; seen=[]
        if u:
            history=[x for x in fs.all_docs('interactions') if x.get('user_id')==u['id'] and x.get('kind')=='product_view']
            history.sort(key=lambda x:x.get('id',0),reverse=True)
            for event in history[:30]:
                match=re.search(r'product:(\d+)',event.get('detail',''))
                if match:
                    pid=int(match.group(1)); seen.append(pid); p=next((x for x in items if x['id']==pid),None)
                    if p and p['category'] not in categories: categories.append(p['category'])
        choices=[p for p in items if (not categories or p.get('category') in categories) and p['id'] not in seen]
        for p in choices:
            rows=[r for r in reviews if r.get('product_id')==p['id'] and r.get('status','approved')=='approved']; scores=[int(r.get('rating',0)) for r in rows]
            linked=[a for a in assets if a.get('product_id')==p['id'] and a.get('filename','').lower().endswith('.glb')]
            p.update(avg_rating=round(sum(scores)/len(scores),1) if scores else None,review_count=len(rows),has_3d_asset=bool(linked),asset_url='/uploads/'+Path(linked[-1]['path']).name if linked else '')
        choices.sort(key=lambda p:(p.get('avg_rating') or 0,p['id']),reverse=True)
        return choices[:8]
    with db() as c:
        if u:
            recent=c.execute("SELECT detail FROM interactions WHERE user_id=? AND kind='product_view' ORDER BY id DESC LIMIT 30",(u['id'],)).fetchall()
            import re
            ids=[]
            for row in recent:
                match=re.search(r'product:(\d+)',row['detail'])
                if match and int(match.group(1)) not in ids: ids.append(int(match.group(1)))
            categories=[]
            if ids:
                marks=','.join('?' for _ in ids)
                categories=[r['category'] for r in c.execute(f'SELECT DISTINCT category FROM products WHERE id IN ({marks})',ids)]
            if categories:
                marks=','.join('?' for _ in categories)
                rows=[dict(r) for r in c.execute(f"SELECT p.*, (SELECT ROUND(AVG(r.rating),1) FROM reviews r WHERE r.product_id=p.id AND r.status='approved') avg_rating,(SELECT COUNT(*) FROM reviews r WHERE r.product_id=p.id AND r.status='approved') review_count,EXISTS(SELECT 1 FROM assets a WHERE a.product_id=p.id AND lower(a.filename) LIKE '%.glb') has_3d_asset FROM products p WHERE p.published=1 AND p.category IN ({marks}) AND p.id NOT IN ({','.join('?' for _ in ids)}) ORDER BY avg_rating DESC,p.id DESC LIMIT 8",[*categories,*ids])]
                if rows: return rows
        return [dict(r) for r in c.execute("SELECT p.*,ROUND(AVG(r.rating),1) avg_rating,COUNT(r.id) review_count,EXISTS(SELECT 1 FROM assets a WHERE a.product_id=p.id AND lower(a.filename) LIKE '%.glb') has_3d_asset FROM products p LEFT JOIN reviews r ON r.product_id=p.id AND r.status='approved' WHERE p.published=1 GROUP BY p.id ORDER BY avg_rating DESC,review_count DESC,p.id DESC LIMIT 8")]

@router.get('/api/admin/scrape-jobs')
def scrape_jobs(u=Depends(admin)):
    if firestore_enabled():
        from . import firestore_store as fs
        return sorted(fs.all_docs('scrape_jobs'),key=lambda r:r['id'],reverse=True)[:100]
    with db() as c: return [dict(r) for r in c.execute('SELECT * FROM scrape_jobs ORDER BY id DESC LIMIT 100')]
@router.get('/api/admin/products')
def admin_products(u=Depends(admin)):
    if firestore_enabled():
        from . import firestore_store as fs
        return sorted(fs.all_docs('products'),key=lambda r:r['id'],reverse=True)
    with db() as c: return [dict(r) for r in c.execute('SELECT * FROM products ORDER BY id DESC')]
@router.post('/api/products')
def add_product(x:ProductIn,u=Depends(admin)):
    validate_category(x.category)
    if firestore_enabled():
        from . import firestore_store as fs
        pid=fs.insert('products',{'name':x.name,'category':x.category,'price':x.price,'description':x.description,'image':x.image,'source':x.source,'created':now(),'published':x.published})
        return fs.get_doc('products',pid)
    with db() as c:
        cur=c.execute('INSERT INTO products(name,category,price,description,image,source,created,published) VALUES(?,?,?,?,?,?,?,?)',(x.name,x.category,x.price,x.description,x.image,x.source,now(),int(x.published))); r=c.execute('SELECT * FROM products WHERE id=?',(cur.lastrowid,)).fetchone()
    return dict(r)
@router.patch('/api/products/{pid}')
def update_product(pid:int,x:ProductIn,u=Depends(admin)):
    validate_category(x.category)
    if firestore_enabled():
        from . import firestore_store as fs
        if not fs.patch('products',pid,{'name':x.name,'category':x.category,'price':x.price,'description':x.description,'image':x.image,'source':x.source,'published':x.published}): raise HTTPException(404,'Product not found')
        return fs.get_doc('products',pid)
    with db() as c:
        if not c.execute('SELECT id FROM products WHERE id=?',(pid,)).fetchone(): raise HTTPException(404,'Product not found')
        c.execute('UPDATE products SET name=?,category=?,price=?,description=?,image=?,source=?,published=? WHERE id=?',(x.name,x.category,x.price,x.description,x.image,x.source,int(x.published),pid)); return dict(c.execute('SELECT * FROM products WHERE id=?',(pid,)).fetchone())
@router.delete('/api/products/{pid}')
def delete_product(pid:int,u=Depends(admin)):
    if firestore_enabled():
        from . import firestore_store as fs
        if not fs.remove('products',pid): raise HTTPException(404,'Product not found')
        for collection in ('reviews','assets','product_images','size_selections','tryon_sessions','recommendations'):
            fs.remove_where(collection,product_id=pid)
        return {'deleted':True}
    with db() as c: c.execute('DELETE FROM products WHERE id=?',(pid,))
    return {'deleted':True}

