"""Optional PyTorch wrist-pose calibration endpoint; never runs on camera frames by default."""
from pathlib import Path
from functools import lru_cache

MODEL_PATH = Path(__file__).with_name('pose_model.pt')
ONNX_PATH = Path(__file__).with_name('pose_model.onnx')

def status():
    if ONNX_PATH.is_file():
        try:
            estimator()
            return {'available':True,'device':'CPU','model':'AccessoryPoseNet (PyTorch trained)','engine':'ONNX Runtime'}
        except Exception as exc:
            return {'available':False,'message':f'ONNX pose model could not be loaded: {str(exc)[:160]}'}
    try:
        import torch
    except ImportError:
        return {'available':False,'message':'PyTorch is not installed. Install requirements-ml.txt and train the model.'}
    if not MODEL_PATH.is_file():
        return {'available':False,'message':'PyTorch installed, but pose_model.pt is missing. Run tools/train_pose_model.py.'}
    try:
        estimator()
        return {'available':True,'device':'CPU','model':'AccessoryPoseNet'}
    except Exception as exc:
        return {'available':False,'message':f'Pose model could not be loaded: {str(exc)[:160]}'}

@lru_cache(maxsize=1)
def estimator():
    if ONNX_PATH.is_file():
        import onnxruntime as ort
        return ort.InferenceSession(str(ONNX_PATH),providers=['CPUExecutionProvider'])
    import torch
    from torch import nn
    class AccessoryPoseNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.net=nn.Sequential(nn.Linear(63,96),nn.ReLU(),nn.Linear(96,48),nn.ReLU(),nn.Linear(48,5))
        def forward(self,x): return self.net(x)
    model=AccessoryPoseNet()
    state=torch.load(MODEL_PATH,map_location='cpu',weights_only=True)
    model.load_state_dict(state); model.eval()
    return model

def estimate(landmarks):
    if ONNX_PATH.is_file():
        import numpy as np
        session=estimator()
        x=np.asarray(landmarks,dtype=np.float32).reshape(1,63)
        y=session.run(None,{session.get_inputs()[0].name:x})[0][0].tolist()
    else:
        import torch
        x=torch.tensor(landmarks,dtype=torch.float32).reshape(1,63)
        with torch.inference_mode(): y=estimator()(x)[0].tolist()
    # Targets: normalized wrist centre x/y, wrist-relative scale, and sin/cos of arm angle.
    return {'x':max(0.0,min(1.0,float(y[0]))),'y':max(0.0,min(1.0,float(y[1]))),
            'scale':max(0.01,min(1.5,float(y[2]))),'angle_sin':max(-1.0,min(1.0,float(y[3]))),
            'angle_cos':max(-1.0,min(1.0,float(y[4])))}
