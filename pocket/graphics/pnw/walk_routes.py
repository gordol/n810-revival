"""Short-range pedestrian routes against the same wall layers as walking."""
from heapq import heappush, heappop
import math


def clear(a,b,blocked):
    n=max(1,math.ceil(math.dist(a,b)/.25))
    return all(not blocked((a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n))
               for i in range(1,n+1))


def search(start,goal,blocked,reach=0.,limit=1400):
    """Yield between batches. Keep the final interaction point independent of hints."""
    step=.6
    def point(node):return start[0]+node[0]*step,start[1]+node[1]*step
    queue=[(0.,0.,(0,0))]
    costs={(0,0):0.}
    parents={(0,0):None}
    for i in range(limit):
        if not queue:return []
        if i%12==0:yield
        _,cost,node=heappop(queue)
        if cost>costs[node]:continue
        p=point(node)
        distance=math.dist(p,goal)
        if distance<=reach or (distance<1.2 and clear(p,goal,blocked)):
            path=[goal] if distance>reach else []
            while node is not None:
                path.append(point(node))
                node=parents[node]
            # String pull only across sampled free space.
            out=[]
            here=path.pop()
            while path:
                dest=path.pop()
                while path and clear(here,path[-1],blocked):
                    dest=path.pop()
                    if len(path)%8==0:yield
                out.append(dest)
                here=dest
            return out
        for dx,dz in ((1,0),(0,1),(-1,0),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)):
            nxt=node[0]+dx,node[1]+dz
            new=cost+step*math.hypot(dx,dz)
            if new>=costs.get(nxt,math.inf):continue
            q=point(nxt)
            if blocked(q) or blocked(((p[0]+q[0])/2,(p[1]+q[1])/2)):continue
            costs[nxt]=new
            parents[nxt]=node
            heappush(queue,(new+1.18*math.dist(q,goal),new,nxt))
    return []


def planner(start,goal,height,layers,reach=0.,limit=1400,avoid=()):
    cache={}
    def blocked(p):
        if p not in cache:
            y=height(*p)+.45
            margin=.32 if math.dist(p,start)<1.1 else .48
            cache[p]=any(math.dist(p,q)<.67 for q in avoid) or any(w.contact(*p,y,margin) for w in layers)
        return cache[p]
    # A long check may require expensive terrain and pavement samples.
    n=max(1,math.ceil(math.dist(start,goal)/.25))
    for i in range(1,n+1):
        if i%48==0:yield
        if blocked(tuple(x+(y-x)*i/n for x,y in zip(start,goal))):break
    else:return [goal]
    return (yield from search(start,goal,blocked,reach,limit))


class Guide:
    def __init__(self,start,goal,height,layers,avoid=()):
        self.layers=layers
        self.goal=goal
        self.start=start
        self.pending=planner(start,goal,height,layers,1.,avoid=avoid)
        self.avoid=avoid
        self.path=[]
        self.last=start
        self.since=None

    def obstruction(self,here,age):
        # If the player is trying to advance but is pinned by a person,
        # curb or parked vehicle, temporarily route around the contact.
        if self.pending or math.dist(self.last,here)>.24:
            self.since=None
            self.last=here
        if self.since is None:self.since=age
        if age-self.since<.35:return
        target=self.path[0] if self.path else self.goal
        dist=math.dist(here,target)
        if dist<.35:return
        return tuple(a+(b-a)*.86/dist for a,b in zip(here,target))

    def next(self,here):
        if self.pending:
            try:next(self.pending)
            except StopIteration as result:
                self.path=result.value
                self.pending=None
        while self.path and math.dist(here,self.path[0])<.14:
            self.start=self.path.pop(0)
        if self.path and self.path[0]!=self.goal:
            return 'Around obstacle',*self.path[0]

    def stale(self,here,goal,layers):
        if self.goal!=goal or self.layers!=layers:return True
        if self.pending:return False
        if not self.path:return math.dist(self.start,here)>6
        target=self.path[0]
        return math.dist(here,target)+math.dist(here,self.start)>math.dist(self.start,target)+2
