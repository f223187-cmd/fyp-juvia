"""Train the optional MediaPipe-hand wrist pose calibrator on augmented synthetic landmarks."""
from pathlib import Path
import math
import torch
from torch import nn

torch.manual_seed(23)
BASE=torch.tensor([
 [0,0,0],[-.035,-.02,0],[-.060,-.06,0],[-.075,-.10,0],[-.090,-.13,0],
 [-.035,-.055,0],[-.045,-.12,0],[-.050,-.18,0],[-.055,-.23,0],
 [0,-.065,0],[0,-.14,0],[0,-.21,0],[0,-.27,0],
 [.035,-.055,0],[.045,-.12,0],[.050,-.18,0],[.055,-.23,0],
 [.070,-.045,0],[.090,-.10,0],[.105,-.15,0],[.120,-.19,0],
],dtype=torch.float32)

def sample(count):
    hands=[]; targets=[]
    for _ in range(count):
        scale=float(torch.empty(1).uniform_(.35,1.7)); angle=float(torch.empty(1).uniform_(-math.pi,math.pi))
        cx,cy=[float(v) for v in torch.empty(2).uniform_(.12,.88)]
        sx,sy=scale*math.cos(angle),scale*math.sin(angle)
        xy=BASE[:,:2]*scale
        x=cx+xy[:,0]*math.cos(angle)-xy[:,1]*math.sin(angle)
        y=cy+xy[:,0]*math.sin(angle)+xy[:,1]*math.cos(angle)
        z=BASE[:,2]*scale+torch.randn(21)*.008
        points=torch.stack([x,y,z],dim=1)+torch.randn(21,3)*.0015
        # Ground truth is directly derived from the transformed landmarks.
        knuckles=points[[5,9,13,17],:2].mean(0); wrist=points[0,:2]
        axis=knuckles-wrist; norm=torch.linalg.vector_norm(axis).clamp_min(1e-6)
        # The synthetic scale is normalized knuckle span; it is a geometric cue, not a physical-size estimate.
        width=torch.linalg.vector_norm(points[5,:2]-points[17,:2]).clamp(.01,1.5)
        targets.append(torch.stack([wrist[0],wrist[1],width,axis[1]/norm,axis[0]/norm]))
        hands.append(points.flatten())
    return torch.stack(hands),torch.stack(targets)

class AccessoryPoseNet(nn.Module):
    def __init__(self):
        super().__init__(); self.net=nn.Sequential(nn.Linear(63,96),nn.ReLU(),nn.Linear(96,48),nn.ReLU(),nn.Linear(48,5))
    def forward(self,x): return self.net(x)

def main():
    x,y=sample(18000); xv,yv=sample(2500); model=AccessoryPoseNet(); opt=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=1e-5)
    for epoch in range(240):
        model.train(); order=torch.randperm(len(x))
        for ids in order.split(256):
            pred=model(x[ids]); loss=nn.functional.smooth_l1_loss(pred,y[ids]); opt.zero_grad(); loss.backward(); opt.step()
        if (epoch+1)%40==0:
            model.eval()
            with torch.no_grad(): err=nn.functional.l1_loss(model(xv),yv).item()
            print(f'epoch {epoch+1:3d}/240 validation MAE {err:.5f}')
    root=Path(__file__).resolve().parents[1]/'juvia'; target=root/'pose_model.pt'; torch.save(model.cpu().state_dict(),target); print(f'Saved {target}')
    model.eval()
    onnx_target=root/'pose_model.onnx'
    torch.onnx.export(model,torch.zeros(1,63),onnx_target,input_names=['landmarks'],output_names=['pose'],dynamic_axes={'landmarks':{0:'batch'},'pose':{0:'batch'}},opset_version=17,dynamo=False)
    print(f'Saved {onnx_target}')

if __name__=='__main__': main()
