from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import FileResponse
from typing import Optional
from pathlib import Path
import os, re, json, secrets
from .core import *
router=APIRouter()

@router.get('/api/history')
def history(u=Depends(current)):
    if firestore_enabled():
        from . import firestore_store as fs
        rows=[r for r in fs.all_docs('interactions') if r.get('user_id')==u['id']]
        return [{k:r.get(k) for k in ('kind','detail','created')} for r in sorted(rows,key=lambda r:r.get('id',0),reverse=True)[:100]]
    with db() as c: return [dict(r) for r in c.execute('SELECT kind,detail,created FROM interactions WHERE user_id=? ORDER BY id DESC LIMIT 100',(u['id'],))]
@router.post('/api/history')
def add_history(x:HistoryIn,u=Depends(current)):
    if x.kind not in {'product_view','try_on'}: raise HTTPException(422,'Unsupported activity type')
    log(u,x.kind,x.detail)
    return {'recorded':True}

@router.get('/api/size-selections')
def get_size_selections(u=Depends(current)):
    if firestore_enabled():
        from . import firestore_store as fs
        return [r for r in fs.all_docs('size_selections') if r.get('user_id')==u['id']]
    with db() as c: return [dict(r) for r in c.execute('SELECT product_id,size,updated FROM size_selections WHERE user_id=?',(u['id'],))]

@router.post('/api/size-selections')
def save_size_selection(x:TryOnIn,u=Depends(current)):
    if x.size not in {'S','M','L'}: raise HTTPException(422,'Size must be S, M, or L')
    if firestore_enabled():
        from . import firestore_store as fs
        if not fs.get_doc('products',x.product_id): raise HTTPException(404,'Product not found')
        previous=fs.find_one('size_selections',user_id=u['id'],product_id=x.product_id)
        data={'user_id':u['id'],'product_id':x.product_id,'size':x.size,'updated':now()}
        if previous: fs.patch('size_selections',previous['id'],data)
        else: fs.insert('size_selections',data)
        return {'saved':True,'product_id':x.product_id,'size':x.size}
    with db() as c:
        if not c.execute('SELECT id FROM products WHERE id=?',(x.product_id,)).fetchone(): raise HTTPException(404,'Product not found')
        c.execute('INSERT INTO size_selections(user_id,product_id,size,updated) VALUES(?,?,?,?) ON CONFLICT(user_id,product_id) DO UPDATE SET size=excluded.size,updated=excluded.updated',(u['id'],x.product_id,x.size,now()))
    return {'saved':True,'product_id':x.product_id,'size':x.size}

@router.post('/api/tryon-sessions')
def save_tryon_session(x:TryOnIn,u=Depends(current)):
    if x.size not in {'S','M','L'}: raise HTTPException(422,'Size must be S, M, or L')
    if firestore_enabled():
        from . import firestore_store as fs
        product=fs.get_doc('products',x.product_id)
        if not product: raise HTTPException(404,'Product not found')
        sid=fs.insert('tryon_sessions',{'user_id':u['id'],'product_id':x.product_id,'size':x.size,'target':x.target[:30],'started':now(),'duration':x.duration})
        log(u,'try_on',f'product:{x.product_id}')
        return {'saved':True,'id':sid}
    with db() as c:
        if not c.execute('SELECT id FROM products WHERE id=?',(x.product_id,)).fetchone(): raise HTTPException(404,'Product not found')
        c.execute('INSERT INTO tryon_sessions(user_id,product_id,size,target,started,duration) VALUES(?,?,?,?,?,?)',(u['id'],x.product_id,x.size,x.target[:30],now(),x.duration))
    return {'saved':True}

