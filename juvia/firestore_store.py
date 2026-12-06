"""Small Firestore document store used when server credentials are configured."""
import json
import os
from functools import lru_cache
from google.oauth2 import service_account
from google.cloud import firestore

PROJECT_ID=os.getenv('FIREBASE_PROJECT_ID','juvia-b0ed2').strip()
SERVICE_ACCOUNT_JSON=os.getenv('FIREBASE_SERVICE_ACCOUNT_JSON','').strip()

def enabled():
    return bool(SERVICE_ACCOUNT_JSON or os.getenv('GOOGLE_APPLICATION_CREDENTIALS'))

@lru_cache(maxsize=1)
def client():
    if SERVICE_ACCOUNT_JSON:
        info=json.loads(SERVICE_ACCOUNT_JSON)
        credentials=service_account.Credentials.from_service_account_info(info)
    else:
        credentials=service_account.Credentials.from_service_account_file(os.environ['GOOGLE_APPLICATION_CREDENTIALS'])
    if credentials.project_id and credentials.project_id!=PROJECT_ID:
        raise RuntimeError(f"Service account belongs to {credentials.project_id}, expected {PROJECT_ID}")
    return firestore.Client(project=PROJECT_ID,credentials=credentials)

def initialize():
    """Fail early on a bad key/project instead of silently writing to local SQLite."""
    client().collection('_juvia_meta').document('connection').set({'project_id':PROJECT_ID,'status':'connected'},merge=True)

def all_docs(collection):
    return [dict(snapshot.to_dict() or {},id=int(snapshot.id) if snapshot.id.isdigit() else snapshot.id) for snapshot in client().collection(collection).stream()]

def get_doc(collection,doc_id):
    snap=client().collection(collection).document(str(doc_id)).get()
    return dict(snap.to_dict() or {},id=int(snap.id) if snap.id.isdigit() else snap.id) if snap.exists else None

def find_one(collection,**criteria):
    for row in all_docs(collection):
        if all(row.get(key)==value for key,value in criteria.items()): return row
    return None

def insert(collection,data):
    ref=client().collection('_juvia_meta').document('counters')
    transaction=client().transaction()
    @firestore.transactional
    def next_id(tx):
        snap=ref.get(transaction=tx); values=snap.to_dict() or {}; value=int(values.get(collection,0))+1
        tx.set(ref,{collection:value},merge=True); return value
    key=next_id(transaction); client().collection(collection).document(str(key)).set({**data,'id':key})
    return key

def put(collection,doc_id,data):
    client().collection(collection).document(str(doc_id)).set({**data,'id':doc_id},merge=True)

def patch(collection,doc_id,data):
    ref=client().collection(collection).document(str(doc_id)); snap=ref.get()
    if not snap.exists: return False
    ref.set(data,merge=True); return True

def remove(collection,doc_id):
    ref=client().collection(collection).document(str(doc_id)); snap=ref.get()
    if not snap.exists: return False
    ref.delete(); return True

def remove_where(collection,**criteria):
    removed=0
    for row in all_docs(collection):
        if all(row.get(key)==value for key,value in criteria.items()):
            client().collection(collection).document(str(row['id'])).delete(); removed+=1
    return removed
