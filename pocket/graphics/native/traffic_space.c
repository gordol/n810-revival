/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Preserve the simulation's mutable 20 m cells and insertion order. Recovery
 * and lane changes can still edit a cell in Python between two queries. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <math.h>
#include <limits.h>

enum { X, Z, HEADING, LENGTH, RADIUS, LEVEL, VX, VZ, FIELDS };
typedef struct { PyObject *names[FIELDS]; } State;
typedef struct { double x,z,heading,length,radius; } Box;
typedef struct { double depth,nx,nz; } Hit;

static inline double value(State *state, PyObject *obj, int field) {
    PyObject *attr = PyObject_GetAttr(obj,state->names[field]);
    if (!attr) return -1.;
    double d = PyFloat_AsDouble(attr);
    Py_DECREF(attr);
    return d;
}

static int box(State *state, PyObject *obj, Box *b) {
    b->x=value(state,obj,X);
    b->z=value(state,obj,Z);
    b->heading=value(state,obj,HEADING);
    b->length=value(state,obj,LENGTH);
    b->radius=value(state,obj,RADIUS);
    return !PyErr_Occurred();
}

/* Separating axes, in the same tie-breaking order as vehicle_impact.contact. */
static int overlap(const Box *a,const Box *b,Hit *hit) {
    double dx=b->x-a->x,dz=b->z-a->z;
    if (hypot(dx,dz)>a->length+b->length+a->radius+b->radius) return 0;
    double sn=sin(a->heading),cs=cos(a->heading),os=sin(b->heading),oc=cos(b->heading);
    double axes[4][2]={{sn,cs},{os,oc},{cs,-sn},{oc,-os}};
    hit->depth=INFINITY;
    for (int i=0;i<4;i++) {
        double x=axes[i][0],z=axes[i][1];
        double span=fabs(x*sn+z*cs)*a->length+fabs(x*cs-z*sn)*a->radius;
        span+=fabs(x*os+z*oc)*b->length+fabs(x*oc-z*os)*b->radius;
        double offset=dx*x+dz*z,depth=span-fabs(offset);
        if (depth<=0) return 0;
        if (depth<hit->depth) {
            hit->depth=depth;
            hit->nx=offset>=0?x:-x;
            hit->nz=offset>=0?z:-z;
        }
    }
    return isfinite(hit->depth);
}

static PyObject *contact(PyObject *module, PyObject *args) {
    State *state=PyModule_GetState(module);
    PyObject *a,*b;
    Box left,right;
    Hit hit;
    if (!PyArg_ParseTuple(args,"OO",&a,&b) || !box(state,a,&left) || !box(state,b,&right)) return NULL;
    if (!overlap(&left,&right,&hit)) Py_RETURN_NONE;
    return Py_BuildValue("(ddd)",hit.depth,hit.nx,hit.nz);
}

/* A conservative broad phase shared by all substeps of the player move.
 * Only survivors need Python pairs or exact separating-axis tests. */
static PyObject *sweep(PyObject *module,PyObject *args) {
    State *state=PyModule_GetState(module);
    PyObject *player,*groups[2],*key,*other;
    Box a;
    double x,z;
    if (!PyArg_ParseTuple(args,"OddO!O!",&player,&x,&z,&PyDict_Type,&groups[0],
                          &PyDict_Type,&groups[1]) || !box(state,player,&a)) return NULL;
    double left=fmin(a.x,x),right=fmax(a.x,x),low=fmin(a.z,z),high=fmax(a.z,z);
    PyObject *result=PyList_New(0);
    if (!result) return NULL;
    for (int i=0;i<2;i++) {
        Py_ssize_t pos=0;
        while (PyDict_Next(groups[i],&pos,&key,&other)) {
            double reach=a.length+value(state,other,LENGTH)+a.radius+value(state,other,RADIUS);
            double u=value(state,other,X),v=value(state,other,Z);
            if (PyErr_Occurred()) goto error;
            if (u<left-reach || u>right+reach || v<low-reach || v>high+reach) continue;
            PyObject *pair=PyTuple_Pack(2,key,other);
            if (!pair) goto error;
            int status=PyList_Append(result,pair);
            Py_DECREF(pair);
            if (status<0) goto error;
        }
    }
    return result;
error:
    Py_DECREF(result);
    return NULL;
}

static int cell(double x,double z,int *ix,int *iz) {
    if (!(fabs(x)<INT_MAX && fabs(z)<INT_MAX)) {
        PyErr_SetString(PyExc_ValueError,"Invalid traffic position");
        return 0;
    }
    *ix=(int)floor(x/20.);
    *iz=(int)floor(z/20.);
    return 1;
}

/* Return a borrowed reference. A missing neighbour does not allocate a dict. */
static PyObject *bucket(PyObject *space,int x,int z,int create) {
    PyObject *key=PyTuple_New(2);
    if (!key) return NULL;
    PyTuple_SET_ITEM(key,0,PyLong_FromLong(x));
    PyTuple_SET_ITEM(key,1,PyLong_FromLong(z));
    if (PyErr_Occurred()) {Py_DECREF(key);return NULL;}
    PyObject *items=PyDict_GetItemWithError(space,key);
    if (!items && create && !PyErr_Occurred()) {
        items=PyDict_New();
        if (items) {
            int status=PyDict_SetItem(space,key,items);
            Py_DECREF(items);
            if (status<0) items=NULL;
        }
    }
    Py_DECREF(key);
    if (items && !PyDict_Check(items)) {
        PyErr_SetString(PyExc_TypeError,"Invalid traffic cell");
        return NULL;
    }
    return items;
}

static int insert(State *state,PyObject *space,PyObject *key,PyObject *body) {
    int x,z;
    double u=value(state,body,X),v=value(state,body,Z);
    if (PyErr_Occurred() || !cell(u,v,&x,&z)) return 0;
    PyObject *items=bucket(space,x,z,1);
    return items && PyDict_SetItem(items,key,body)==0;
}

static PyObject *index_bodies(PyObject *module, PyObject *bodies) {
    if (!PyDict_Check(bodies)) return PyErr_Format(PyExc_TypeError,"Expected traffic bodies");
    PyObject *space=PyDict_New(),*key,*body;
    if (!space) return NULL;
    Py_ssize_t pos=0;
    while (PyDict_Next(bodies,&pos,&key,&body)) {
        if (!insert(PyModule_GetState(module),space,key,body)) {
            Py_DECREF(space);
            return NULL;
        }
    }
    return space;
}

static PyObject *reserve(PyObject *module,PyObject *args) {
    PyObject *space,*key,*body;
    if (!PyArg_ParseTuple(args,"O!OO",&PyDict_Type,&space,&key,&body) ||
        !insert(PyModule_GetState(module),space,key,body)) return NULL;
    Py_RETURN_NONE;
}

static PyObject *query(PyObject *module,PyObject *args,int crossing) {
    State *state=PyModule_GetState(module);
    PyObject *space,*key,*body;
    Box self={0},other;
    double level,speed=0,clearance=0;
    if (crossing) {
        if (!PyArg_ParseTuple(args,"O!Oddddddd",&PyDict_Type,&space,&key,&self.x,&self.z,
                              &level,&self.heading,&speed,&self.length,&clearance)) return NULL;
    } else {
        if (!PyArg_ParseTuple(args,"O!OO",&PyDict_Type,&space,&key,&body) || !box(state,body,&self)) return NULL;
        level=value(state,body,LEVEL);
        if (PyErr_Occurred()) return NULL;
    }
    int ix,iz;
    if (!cell(self.x,self.z,&ix,&iz)) return NULL;
    double sn=sin(self.heading),cs=cos(self.heading);
    for (int u=ix-1;u<=ix+1;u++) for (int v=iz-1;v<=iz+1;v++) {
        PyObject *items=bucket(space,u,v,0);
        if (!items) {
            if (PyErr_Occurred()) return NULL;
            continue;
        }
        PyObject *peer,*obj;
        Py_ssize_t pos=0;
        while (PyDict_Next(items,&pos,&peer,&obj)) {
            int same=PyObject_RichCompareBool(peer,key,Py_EQ);
            if (same<0) return NULL;
            if (same) continue;
            double diff=fabs(level-value(state,obj,LEVEL));
            if (PyErr_Occurred()) return NULL;
            if (!crossing) {
                if (diff>=2.7) continue;
                if (!box(state,obj,&other)) return NULL;
                Hit hit;
                if (overlap(&self,&other,&hit))
                    return Py_BuildValue("(OO(ddd))",peer,obj,hit.depth,hit.nx,hit.nz);
                continue;
            }
            if (diff>2.7) continue;
            double angle=value(state,obj,HEADING);
            if (PyErr_Occurred()) return NULL;
            double os=sin(angle),oc=cos(angle),det=sn*oc-cs*os;
            if (fabs(det)<.45) continue;
            double dx=value(state,obj,X)-self.x,dz=value(state,obj,Z)-self.z;
            double margin=self.length+value(state,obj,RADIUS)+1.,length=value(state,obj,LENGTH);
            if (PyErr_Occurred()) return NULL;
            double ahead=(dx*oc-dz*os)/det,approach=(dx*cs-dz*sn)/det;
            if (!(margin-.2<ahead && ahead<22 && -length-1<approach && approach<22)) continue;
            if (fabs(approach)>=length+1.) {
                double pace=hypot(value(state,obj,VX),value(state,obj,VZ));
                if (PyErr_Occurred()) return NULL;
                if (pace<=.35) continue;
                double lead=ahead/fmax(1.,speed)-approach/pace;
                if (lead<-.25) continue;
                if (lead<=.25 && PyTuple_Check(peer) && PyTuple_Size(peer)>0 && PyLong_Check(PyTuple_GetItem(peer,0))) {
                    int yields=PyObject_RichCompareBool(key,peer,Py_LT);
                    if (yields<0) return NULL;
                    if (yields) continue;
                }
            }
            clearance=fmin(clearance,ahead-margin);
        }
    }
    if (crossing) return PyFloat_FromDouble(clearance);
    Py_RETURN_NONE;
}

/* Finished wall bins contain immutable numeric edges. For sloping triangles,
 * clip the nearest point to the interval occupied at the probe height. */
static PyObject *wall_contact(PyObject *module,PyObject *args) {
    (void)module;
    PyObject *walls;
    double x,z,y,radius;
    if (!PyArg_ParseTuple(args,"O!dddd",&PyTuple_Type,&walls,&x,&z,&y,&radius)) return NULL;
    for (Py_ssize_t i=0;i<PyTuple_GET_SIZE(walls);i++) {
        PyObject *edge=PyTuple_GET_ITEM(walls,i);
        if (!PyTuple_Check(edge) || (PyTuple_GET_SIZE(edge)!=6 && PyTuple_GET_SIZE(edge)!=9))
            return PyErr_Format(PyExc_ValueError,"Invalid wall edge");
        double e[9];
        for (Py_ssize_t j=0;j<PyTuple_GET_SIZE(edge);j++) {
            e[j]=PyFloat_AsDouble(PyTuple_GET_ITEM(edge,j));
            if (PyErr_Occurred()) return NULL;
        }
        if (y<e[4]-.1 || y>e[5]+.1) continue;
        double u=x-e[0],v=z-e[1],dx=e[2],dz=e[3];
        double t=fmax(0.,fmin(1.,(u*dx+v*dz)/fmax(.0001,dx*dx+dz*dz)));
        double nx=u-t*dx,nz=v-t*dz,d=hypot(nx,nz);
        if (d>=radius) continue;
        if (PyTuple_GET_SIZE(edge)==9) {
            int below=y<e[6]+t*(e[8]-e[6])-.1;
            if (below || y>e[7]+t*(e[8]-e[7])+.1) {
                double start=below?e[6]:e[7];
                if (start==e[8]) continue;
                t=((below?y+.1:y-.1)-start)/(e[8]-start);
                if (t<0 || t>1) continue;
                nx=u-t*dx;nz=v-t*dz;d=hypot(nx,nz);
            }
        }
        if (d>.00001 && d<radius) return Py_BuildValue("(dd)",nx/d,nz/d);
    }
    Py_RETURN_NONE;
}

static PyObject *obstruction(PyObject *m,PyObject *a) {return query(m,a,0);}
static PyObject *clearance(PyObject *m,PyObject *a) {return query(m,a,1);}
static PyMethodDef methods[]={
    {"wall_contact",wall_contact,METH_VARARGS,NULL},
    {"sweep",sweep,METH_VARARGS,NULL},
    {"contact",contact,METH_VARARGS,NULL}, {"index_bodies",index_bodies,METH_O,NULL},
    {"reserve",reserve,METH_VARARGS,NULL}, {"obstruction",obstruction,METH_VARARGS,NULL},
    {"clearance",clearance,METH_VARARGS,NULL}, {NULL,NULL,0,NULL}
};
static int clear(PyObject *m) {
    State *state=PyModule_GetState(m);
    for (int i=0;i<FIELDS;i++) Py_CLEAR(state->names[i]);
    return 0;
}
static void release(void *m) {clear(m);}
static struct PyModuleDef module={
    PyModuleDef_HEAD_INIT,"_traffic_space",NULL,sizeof(State),methods,NULL,NULL,clear,release
};
PyMODINIT_FUNC PyInit__traffic_space(void) {
    const char *names[]={"x","z","heading","length","radius","elevation","vx","vz"};
    PyObject *m=PyModule_Create(&module);
    if (!m) return NULL;
    State *state=PyModule_GetState(m);
    for (int i=0;i<FIELDS;i++) {
        state->names[i]=PyUnicode_InternFromString(names[i]);
        if (!state->names[i]) {Py_DECREF(m);return NULL;}
    }
    return m;
}
