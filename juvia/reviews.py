from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import FileResponse
from typing import Optional
from pathlib import Path
import os, re, json, secrets
from .core import *
router=APIRouter()

@router.post('/api/products/{pid}/reviews')
def review(pid:int,x:ReviewIn,u=Depends(current)):
    if firestore_enabled():
        from . import firestore_store as fs
        if not fs.get_doc('products',pid): raise HTTPException(404,'Product not found')
        if fs.find_one('reviews',product_id=pid,user_id=u['id']): raise HTTPException(409,'You have already reviewed this product')
        rid=fs.insert('reviews',{'product_id':pid,'user_id':u['id'],'rating':x.rating,'text':x.text,'created':now(),'status':'pending'})
        log(u,'review',f'product:{pid}'); return fs.get_doc('reviews',rid)
    with db() as c:
        if not c.execute('SELECT id FROM products WHERE id=?',(pid,)).fetchone(): raise HTTPException(404,'Product not found')
        try: cur=c.execute("INSERT INTO reviews(product_id,user_id,rating,text,created,status) VALUES(?,?,?,?,?,'pending')",(pid,u['id'],x.rating,x.text,now()))
        except sqlite3.IntegrityError: raise HTTPException(409,'You have already reviewed this product')
        row=c.execute('SELECT * FROM reviews WHERE id=?',(cur.lastrowid,)).fetchone()
    log(u,'review',f'product:{pid}'); return {**dict(row),'status':'pending'}
@router.get('/api/products/{pid}/reviews')
def reviews(pid:int):
    if firestore_enabled():
        from . import firestore_store as fs
        rows=[r for r in fs.all_docs('reviews') if r.get('product_id')==pid and r.get('status','approved')=='approved']
        users={u['id']:u for u in fs.all_docs('users')}
        for row in rows: row['name']=users.get(row.get('user_id'),{}).get('name','Juvia customer')
        return sorted(rows,key=lambda r:r['id'],reverse=True)
    with db() as c: return [dict(r) for r in c.execute("SELECT r.*,u.name FROM reviews r JOIN users u ON u.id=r.user_id WHERE product_id=? AND r.status='approved' ORDER BY r.id DESC",(pid,))]

@router.get('/api/admin/reviews')
def admin_reviews(status:str='pending',u=Depends(admin)):
    if status not in {'pending','approved','rejected'}: raise HTTPException(422,'Invalid review status')
    if firestore_enabled():
        from . import firestore_store as fs
        rows=[r for r in fs.all_docs('reviews') if r.get('status','approved')==status]
        users={x['id']:x for x in fs.all_docs('users')}; products={x['id']:x for x in fs.all_docs('products')}
        for row in rows:
            row['user_name']=users.get(row.get('user_id'),{}).get('name','Juvia customer'); row['product_name']=products.get(row.get('product_id'),{}).get('name','Deleted product')
        return sorted(rows,key=lambda r:r['id'],reverse=True)
    with db() as c: return [dict(r) for r in c.execute('SELECT r.*,u.name user_name,p.name product_name FROM reviews r JOIN users u ON u.id=r.user_id JOIN products p ON p.id=r.product_id WHERE r.status=? ORDER BY r.id DESC',(status,))]

@router.patch('/api/admin/reviews/{rid}')
def moderate_review(rid:int,x:ReviewStatusIn,u=Depends(admin)):
    if x.status not in {'approved','rejected'}: raise HTTPException(422,'Status must be approved or rejected')
    if firestore_enabled():
        from . import firestore_store as fs
        if not fs.patch('reviews',rid,{'status':x.status}): raise HTTPException(404,'Review not found')
        return {'id':rid,'status':x.status}
    with db() as c:
        cur=c.execute('UPDATE reviews SET status=? WHERE id=?',(x.status,rid))
        if not cur.rowcount: raise HTTPException(404,'Review not found')
    return {'id':rid,'status':x.status}

