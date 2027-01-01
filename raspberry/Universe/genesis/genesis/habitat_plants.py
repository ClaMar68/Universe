import numpy as np
from math import cos,sin,pi
from .inhabitant_viewer import SceneryBatch


FOOD_NAMES={1:"wild fruit",2:"berries",3:"nuts and seeds",4:"edible roots"}


class HabitatPlants:
    def __init__(self,parent,region,sites):
        self.root=parent.attachNewNode("riparian food plants")
        self.sites=tuple(sites)
        self.plants=[]
        self.last=None
        prototypes={}
        for site in self.sites:
            key=site.food,site.seed%12
            if len(self.sites)>200 and key in prototypes:
                original,radius=prototypes[key]
                node=original.copyTo(self.root)
                node.setPos(site.x,site.y,float(region.ground(site.x,site.y)))
                node.setScale(site.radius/radius)
                children=list(node.getChildren())
                self.plants.append((node,children[1],list(children[2:])))
            else:
                plant=self._make(region,site)
                self.plants.append(plant)
                prototypes[key]=(plant[0],site.radius)

    def _make(self,region,site):
        rng=np.random.default_rng(site.seed)
        z=float(region.ground(site.x,site.y))
        node=self.root.attachNewNode(FOOD_NAMES[site.food])
        node.setPos(site.x,site.y,z)
        twig=SceneryBatch()
        leaves=SceneryBatch()
        fruit=[SceneryBatch() for _ in range(3)]
        r=site.radius
        if site.food==4:
            for i in range(8):
                angle=i*2*pi/8+rng.uniform(-.35,.35)
                h=rng.uniform(.15,.35)
                reach=rng.uniform(.28,.65)*r
                dx,dy=cos(angle),sin(angle)
                tip=(dx*reach,dy*reach,h)
                twig.tube((0,0,.025),(tip[0]*.45,tip[1]*.45,h*.55),.012,.004,(.32,.42,.18),4)
                center=(tip[0]*.70,tip[1]*.70,h*.76)
                side=(-dy,dx)
                w=rng.uniform(.07,.13)*r
                k=leaves.vertex((0,0,.03),(.20,.34,.11))
                leaves.vertex((center[0]+side[0]*w,center[1]+side[1]*w,center[2]),(.25,.42,.14))
                leaves.vertex(tip,(.38,.50,.20))
                leaves.vertex((center[0]-side[0]*w,center[1]-side[1]*w,center[2]),(.28,.43,.13))
                leaves.faces.extend(((k,k+1,k+2),(k,k+2,k+3)))
        else:
            height=(1.15 if site.food==2 else 1.65 if site.food==3 else 2.0)*r
            branch_count=8 if site.food==2 else 7
            for i in range(branch_count):
                angle=i*2*pi/branch_count+rng.uniform(-.35,.35)
                dx,dy=cos(angle),sin(angle)
                root=(dx*r*.08,dy*r*.08,0.)
                tip=(dx*r*rng.uniform(.42,.85),dy*r*rng.uniform(.42,.85),height*rng.uniform(.6,1.05))
                twig.tube(root,tip,.027*r,.005*r,(.28,.21,.13),5)
                for j in range(3):
                    f=.42+j*.23
                    start=np.array(root)*(1-f)+np.array(tip)*f
                    a=angle+(-1 if j%2 else 1)*rng.uniform(.4,1.1)
                    t=start+np.array((cos(a)*r*.35,sin(a)*r*.35,height*.13))
                    twig.tube(start,t,.009*r,.002*r,(.30,.24,.14),4)
                    tone=np.array((.23,.37,.11))*rng.uniform(.78,1.16)
                    leaves.ellipsoid(t,(.28*r,.22*r,.15*r),tuple(tone),rng,7,4,.28)
                    for k in range(3):
                        point=t+rng.uniform(-.14,.14,3)*r
                        point[2]-=.04*r
                        if site.food==2:
                            color=(.48,.055,.035) if site.seed%2 else (.63,.13,.06)
                            size=.018*r
                        elif site.food==1:
                            color=(.66,.25,.085) if site.seed%2 else (.48,.52,.11)
                            size=.045*r
                        else:
                            point[2]=.04
                            color=(.45,.29,.12)
                            size=.024*r
                        fruit[(i+j+k)%3].ellipsoid(point,(size,size*.86,size*.94),color,rng,6,4,.10)
        node.attachNewNode(twig.node("stems")).setTwoSided(True)
        leaf_node=node.attachNewNode(leaves.node("foliage"))
        leaf_node.setTwoSided(True)
        berries=[]
        if site.food!=4:
            for b in fruit:
                n=node.attachNewNode(b.node("edible produce"))
                n.setTwoSided(True)
                n.hide()
                berries.append(n)
        return node,leaf_node,berries

    def update(self,stock,foliage,snow):
        state=(tuple(round(v,3) for v in stock),round(foliage,2),round(snow,1))
        if state==self.last:
            return
        self.last=state
        for i,(site,(_,leaf,produce)) in enumerate(zip(self.sites,self.plants)):
            green=site.food==4 or site.food==2 and site.seed%3==0
            show_leaf=(green and snow<12.) or foliage>.12
            leaf.show() if show_leaf else leaf.hide()
            if site.food==4:
                leaf.setColorScale(.95,.97,.88,1.)
            else:
                leaf.setColorScale(1.,.70+.30*foliage,.75+.25*foliage,1.)
            amount=stock[i] if i<len(stock) else 0.
            for j,n in enumerate(produce):
                threshold=(.002,.025,.12)[j]
                if snow<8. and amount>threshold:
                    n.show()
                else:
                    n.hide()
