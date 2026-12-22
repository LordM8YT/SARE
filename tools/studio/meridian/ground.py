"""Stand-in ground (replaced by the ground part)."""
from kit import *
import plan as P
material('gr_asphalt',8,lambda: image(0.42+0.12*cloud(512,8,6,1)))
material('gr_land',12,lambda: image(0.75+0.25*cloud(512,8,6,2),'#9aa86a'))
def build(w):
    m=Mesh()
    H=P.height
    m.poly('gr_asphalt',P.carriageways(),H,cell=20)
    m.poly('gr_asphalt',P.pavements(),lambda x,y:H(x,y)+.15,'#ffffff',cell=20)
    for b in P.blocks(): m.poly('gr_land',b,lambda x,y:H(x,y)+.12,cell=20)
    w.place(w.model('ground',m),(0,0,0),group='Ground')
