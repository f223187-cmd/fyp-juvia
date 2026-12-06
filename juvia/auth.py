from fastapi import APIRouter, HTTPException, Depends, UploadFile, File
from fastapi.responses import FileResponse
from typing import Optional
from pathlib import Path
import os, re, json, secrets
from .core import *
router=APIRouter()

@router.post('/api/auth/register')
def register(x:Credentials):
    email=x.email.strip().lower()
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email): raise HTTPException(422,'Enter a valid email')
    try:
        role='admin' if email==os.getenv('JUVIA_ADMIN_EMAIL','').strip().lower() and os.getenv('JUVIA_ADMIN_EMAIL') else 'customer'
        if firestore_enabled():
            from . import firestore_store as fs
            if fs.find_one('users',email=email): raise HTTPException(409,'Email already registered')
            uid=fs.insert('users',{'email':email,'name':x.name.strip() or email.split('@')[0],'password':pw_hash(x.password),'role':role,'created':now(),'profile':{}})
            u=fs.get_doc('users',uid); return {'token':token(uid),'user':{k:u[k] for k in ('id','email','name','role')}}
        with db() as c: cur=c.execute('INSERT INTO users(email,name,password,role,created) VALUES(?,?,?,?,?)',(email,x.name.strip() or email.split('@')[0],pw_hash(x.password),role,now())); uid=cur.lastrowid
    except sqlite3.IntegrityError: raise HTTPException(409,'Email already registered')
    with db() as c: u=dict(c.execute('SELECT id,email,name,role FROM users WHERE id=?',(uid,)).fetchone())
    return {'token':token(uid),'user':u}
@router.post('/api/auth/login')
def login(x:Credentials):
    if firestore_enabled():
        from . import firestore_store as fs
        r=fs.find_one('users',email=x.email.strip().lower())
        if not r or not pw_ok(x.password,r.get('password','')): raise HTTPException(401,'Email or password is incorrect')
        return {'token':token(r['id']),'user':{k:r[k] for k in ('id','email','name','role')}}
    with db() as c: r=c.execute('SELECT * FROM users WHERE email=?',(x.email.strip().lower(),)).fetchone()
    if not r or not pw_ok(x.password,r['password']): raise HTTPException(401,'Email or password is incorrect')
    return {'token':token(r['id']),'user':{'id':r['id'],'email':r['email'],'name':r['name'],'role':r['role']}}
@router.get('/api/auth/me')
def me(u=Depends(current)):
    if firestore_enabled():
        from . import firestore_store as fs
        row=fs.get_doc('users',u['id']); return {**u,'profile':(row or {}).get('profile',{})}
    with db() as c: row=c.execute('SELECT profile FROM users WHERE id=?',(u['id'],)).fetchone()
    try: profile=json.loads(row['profile'] or '{}') if row else {}
    except (ValueError,TypeError): profile={}
    return {**u,'profile':profile}

@router.patch('/api/auth/me')
def update_me(x:ProfileIn,u=Depends(current)):
    if x.preferred_size not in {'S','M','L'}: raise HTTPException(422,'Preferred size must be S, M, or L')
    if firestore_enabled():
        from . import firestore_store as fs
        fs.patch('users',u['id'],{'name':x.name.strip(),'profile':{'preferred_size':x.preferred_size}})
        return {**u,'name':x.name.strip(),'profile':{'preferred_size':x.preferred_size}}
    with db() as c:
        c.execute('UPDATE users SET name=?,profile=? WHERE id=?',(x.name.strip(),json.dumps({'preferred_size':x.preferred_size}),u['id']))
        return {**u,'name':x.name.strip(),'profile':{'preferred_size':x.preferred_size}}

