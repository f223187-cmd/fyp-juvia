from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel,Field
from .core import current
from . import pose_ml

router=APIRouter()

@router.get('/api/vto/status')
def vto_status(user=Depends(current)):
    return {'mode':'on-device','engine':'MediaPipe Tasks Vision (browser)','captures_stored_on_server':False}

class PoseEstimateIn(BaseModel):
    landmarks:list[list[float]]=Field(min_length=21,max_length=21)

@router.get('/api/pose/ml-status')
def ml_status(): return pose_ml.status()

@router.post('/api/pose/estimate')
def pose_estimate(x:PoseEstimateIn):
    if len(x.landmarks)!=21 or any(len(p)!=3 for p in x.landmarks): raise HTTPException(422,'Provide 21 MediaPipe landmarks with x, y, z coordinates')
    if any(not all(-2<=float(v)<=2 for v in p) for pnt in x.landmarks for p in pnt): raise HTTPException(422,'Landmark values are outside the supported range')
    info=pose_ml.status()
    if not info.get('available'): raise HTTPException(503,info['message'])
    try: return pose_ml.estimate(x.landmarks)
    except Exception as exc: raise HTTPException(503,f'Pose inference failed: {str(exc)[:160]}')
