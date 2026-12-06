from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import FileResponse
from typing import Optional
from pathlib import Path
import os, re, json, secrets
import struct
from .core import *
router=APIRouter()

@router.post('/api/assets')
async def asset(product_id:Optional[int]=None,file:UploadFile=File(...),u=Depends(admin)):
    ext=Path(file.filename or '').suffix.lower()
    if ext!='.glb': raise HTTPException(415,'Upload a self-contained GLB asset for virtual try-on')
    if product_id is not None:
        if firestore_enabled():
            from . import firestore_store as fs
            if not fs.get_doc('products',product_id): raise HTTPException(404,'Product not found')
        else:
            with db() as c:
                if not c.execute('SELECT id FROM products WHERE id=?',(product_id,)).fetchone(): raise HTTPException(404,'Product not found')
    raw=await file.read(50*1024*1024+1)
    if not raw: raise HTTPException(400,'Asset file is empty')
    if len(raw)>50*1024*1024: raise HTTPException(413,'Asset exceeds 50 MB')
    if len(raw)<12 or raw[:4]!=b'glTF' or struct.unpack_from('<I',raw,4)[0]!=2 or struct.unpack_from('<I',raw,8)[0]!=len(raw):
        raise HTTPException(400,'File is not a valid GLB 2.0 asset')
    safe=f'{secrets.token_hex(12)}{ext}'; path=UPLOADS/safe; path.write_bytes(raw)
    if firestore_enabled():
        from . import firestore_store as fs
        aid=fs.insert('assets',{'product_id':product_id,'filename':file.filename,'path':path.name,'created':now()})
        return {'id':aid,'filename':file.filename,'url':'/uploads/'+path.name}
    with db() as c:
        cur=c.execute('INSERT INTO assets(product_id,filename,path,created) VALUES(?,?,?,?)',(product_id,file.filename,path.name,now())); return {'id':cur.lastrowid,'filename':file.filename,'url':'/uploads/'+path.name}
@router.post('/api/product-images')
async def product_image(file:UploadFile=File(...),u=Depends(admin)):
    ext=Path(file.filename or '').suffix.lower(); allowed={'.jpg','.jpeg','.png','.webp'}
    if ext not in allowed or file.content_type not in {'image/jpeg','image/png','image/webp'}: raise HTTPException(415,'Upload a JPG, PNG, or WebP image')
    raw=await file.read(10*1024*1024+1)
    if not raw: raise HTTPException(400,'Image file is empty')
    if len(raw)>10*1024*1024: raise HTTPException(413,'Image exceeds 10 MB')
    name=f'{secrets.token_hex(12)}{ext}';(UPLOADS/name).write_bytes(raw)
    return {'filename':file.filename,'url':'/uploads/'+name}
@router.get('/api/assets')
def assets(u=Depends(admin)):
    if firestore_enabled():
        from . import firestore_store as fs
        return sorted(fs.all_docs('assets'),key=lambda r:r['id'],reverse=True)
    with db() as c: return [dict(r) for r in c.execute('SELECT id,product_id,filename,path,created FROM assets ORDER BY id DESC')]

@router.get('/api/admin/product-images')
def admin_product_images(u=Depends(admin)):
    if firestore_enabled():
        from . import firestore_store as fs
        products={p['id']:p for p in fs.all_docs('products')}; rows=fs.all_docs('product_images')
        for row in rows: row['product_name']=products.get(row.get('product_id'),{}).get('name','Deleted product')
        return sorted(rows,key=lambda r:r['id'],reverse=True)
    with db() as c: return [dict(r) for r in c.execute('SELECT i.*,p.name product_name FROM product_images i JOIN products p ON p.id=i.product_id ORDER BY i.id DESC')]

@router.get('/api/products/{pid}/images')
def approved_product_images(pid:int):
    if firestore_enabled():
        from . import firestore_store as fs
        product=fs.get_doc('products',pid)
        if not product or not product.get('published',True): raise HTTPException(404,'Product not found')
        rows=[r for r in fs.all_docs('product_images') if r.get('product_id')==pid and r.get('status')=='approved']
        for row in rows: row['url']='/uploads/'+Path(row['path']).name
        return sorted(rows,key=lambda r:r['id'],reverse=True)
    with db() as c:
        if not c.execute('SELECT id FROM products WHERE id=? AND published=1',(pid,)).fetchone(): raise HTTPException(404,'Product not found')
        rows=[dict(r) for r in c.execute("SELECT id,filename,path,angle FROM product_images WHERE product_id=? AND status='approved' ORDER BY id DESC",(pid,))]
    for row in rows: row['url']='/uploads/'+Path(row['path']).name
    return rows

@router.post('/api/admin/products/{pid}/images')
async def add_product_image(pid:int,file:UploadFile=File(...),angle:str='',u=Depends(admin)):
    ext=Path(file.filename or '').suffix.lower(); allowed={'.jpg','.jpeg','.png','.webp'}
    if ext not in allowed or file.content_type not in {'image/jpeg','image/png','image/webp'}: raise HTTPException(415,'Upload a JPG, PNG, or WebP image')
    if firestore_enabled():
        from . import firestore_store as fs
        if not fs.get_doc('products',pid): raise HTTPException(404,'Product not found')
    else:
        with db() as c:
            if not c.execute('SELECT id FROM products WHERE id=?',(pid,)).fetchone(): raise HTTPException(404,'Product not found')
    raw=await file.read(10*1024*1024+1)
    if not raw: raise HTTPException(400,'Image file is empty')
    if len(raw)>10*1024*1024: raise HTTPException(413,'Image exceeds 10 MB')
    name=f'{secrets.token_hex(12)}{ext}'; (UPLOADS/name).write_bytes(raw)
    if firestore_enabled():
        from . import firestore_store as fs
        iid=fs.insert('product_images',{'product_id':pid,'filename':file.filename,'path':name,'angle':angle[:80],'status':'pending','created':now()})
        return {'id':iid,'filename':file.filename,'url':'/uploads/'+name,'status':'pending'}
    with db() as c:
        cur=c.execute("INSERT INTO product_images(product_id,filename,path,angle,status,created) VALUES(?,?,?,?,'pending',?)",(pid,file.filename,name,angle[:80],now()))
        return {'id':cur.lastrowid,'filename':file.filename,'url':'/uploads/'+name,'status':'pending'}

@router.patch('/api/admin/product-images/{image_id}')
def moderate_product_image(image_id:int,x:ReviewStatusIn,u=Depends(admin)):
    if x.status not in {'approved','rejected'}: raise HTTPException(422,'Status must be approved or rejected')
    if firestore_enabled():
        from . import firestore_store as fs
        row=fs.get_doc('product_images',image_id)
        if not row: raise HTTPException(404,'Product image not found')
        fs.patch('product_images',image_id,{'status':x.status})
        if x.status=='approved':
            product=fs.get_doc('products',row['product_id']); url='/uploads/'+Path(row['path']).name
            if x.cover or not product.get('image'): fs.patch('products',row['product_id'],{'image':url})
        return {'id':image_id,'status':x.status}
    with db() as c:
        row=c.execute('SELECT product_id,path FROM product_images WHERE id=?',(image_id,)).fetchone()
        if not row: raise HTTPException(404,'Product image not found')
        c.execute('UPDATE product_images SET status=? WHERE id=?',(x.status,image_id))
        if x.status=='approved':
            if x.cover: c.execute('UPDATE products SET image=? WHERE id=?',('/uploads/'+Path(row['path']).name,row['product_id']))
            else: c.execute('UPDATE products SET image=CASE WHEN image IS NULL OR image=\'\' THEN ? ELSE image END WHERE id=?',('/uploads/'+Path(row['path']).name,row['product_id']))
    return {'id':image_id,'status':x.status}

@router.delete('/api/admin/assets/{asset_id}')
def delete_asset(asset_id:int,u=Depends(admin)):
    if firestore_enabled():
        from . import firestore_store as fs
        row=fs.get_doc('assets',asset_id)
        if not row: raise HTTPException(404,'Asset not found')
        fs.remove('assets',asset_id)
        path=UPLOADS/Path(row['path']).name
        if path.is_file(): path.unlink()
        return {'deleted':True}
    with db() as c:
        row=c.execute('SELECT path FROM assets WHERE id=?',(asset_id,)).fetchone()
        if not row: raise HTTPException(404,'Asset not found')
        c.execute('DELETE FROM assets WHERE id=?',(asset_id,))
    path=UPLOADS/Path(row['path']).name
    if path.is_file(): path.unlink()
    return {'deleted':True}
@router.get('/api/products/{pid}/asset')
def product_asset(pid:int):
    if firestore_enabled():
        from . import firestore_store as fs
        product=fs.get_doc('products',pid)
        if not product or not product.get('published',True): raise HTTPException(404,'Product asset not found')
        assets=[a for a in fs.all_docs('assets') if a.get('product_id')==pid and a.get('filename','').lower().endswith('.glb')]
        if not assets: raise HTTPException(404,'Product asset not found')
        asset=max(assets,key=lambda a:a['id'])
        return {'filename':asset['filename'],'url':'/uploads/'+Path(asset['path']).name}
    with db() as c:
        product=c.execute('SELECT published FROM products WHERE id=?',(pid,)).fetchone()
        if not product or not product['published']: raise HTTPException(404,'Product asset not found')
        asset=c.execute("SELECT filename,path FROM assets WHERE product_id=? AND lower(filename) LIKE '%.glb' ORDER BY id DESC LIMIT 1",(pid,)).fetchone()
    if not asset: raise HTTPException(404,'Product asset not found')
    return {'filename':asset['filename'],'url':'/uploads/'+Path(asset['path']).name}
@router.get('/uploads/{name}')
def get_upload(name:str):
    p=UPLOADS/Path(name).name
    if not p.is_file(): p=ROOT/'web'/'assets'/'models'/Path(name).name
    if not p.is_file(): raise HTTPException(404,'Asset not found')
    return FileResponse(p)

