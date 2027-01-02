from math import floor, hypot


def visual_ground(region,x,y):
    if max(abs(x),abs(y))<=256. or region.radius<=256.:
        return float(region.ground(x,y))
    step=4.
    axis=region.axis
    spacing=float(axis[1]-axis[0])
    stride=int(round(step/spacing))
    limit=(len(axis)-1)//stride
    fx=max(0.,min(limit,(x+region.radius)/step))
    fy=max(0.,min(limit,(y+region.radius)/step))
    i,j=min(floor(fx),limit-1),min(floor(fy),limit-1)
    u,v=fx-i,fy-j
    h=region.heights
    a,b,c,d=(float(h[j*stride,i*stride]),float(h[j*stride,(i+1)*stride]),
             float(h[(j+1)*stride,i*stride]),float(h[(j+1)*stride,(i+1)*stride]))
    return a+u*(b-a)+v*(c-a) if u+v<=1. else d+(1-u)*(c-d)+(1-v)*(b-d)


def resting_heights(items,ground):
    placed={}
    buckets={}
    for identity,x,y,stack,radius,bottom,top in sorted(items,key=lambda row:(row[3],row[0])):
        surface=ground(x,y)
        ix,iy=floor(x/4),floor(y/4)
        if stack>0.:
            for a in range(ix-2,ix+3):
                for b in range(iy-2,iy+3):
                    for ox,oy,r,upper in buckets.get((a,b),()):
                        if hypot(x-ox,y-oy)<r+radius*.30 and upper>=surface:
                            surface=max(surface,upper)
        origin=surface-bottom
        placed[identity]=origin
        buckets.setdefault((ix,iy),[]).append((x,y,radius,origin+top))
    return placed
