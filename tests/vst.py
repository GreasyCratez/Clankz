# minimal VST2 host for independent checks (ctypes)
import ctypes as C, numpy as np
HM=C.CFUNCTYPE(C.c_ssize_t,C.c_void_p,C.c_int32,C.c_int32,C.c_ssize_t,C.c_void_p,C.c_float)
class AE(C.Structure): pass
DF=C.CFUNCTYPE(C.c_ssize_t,C.POINTER(AE),C.c_int32,C.c_int32,C.c_ssize_t,C.c_void_p,C.c_float)
PF=C.CFUNCTYPE(None,C.POINTER(AE),C.POINTER(C.POINTER(C.c_float)),C.POINTER(C.POINTER(C.c_float)),C.c_int32)
SF=C.CFUNCTYPE(None,C.POINTER(AE),C.c_int32,C.c_float); GF=C.CFUNCTYPE(C.c_float,C.POINTER(AE),C.c_int32)
AE._fields_=[('magic',C.c_int32),('disp',DF),('proc',C.c_void_p),('setp',SF),('getp',GF),('np',C.c_int32),('n',C.c_int32),('ni',C.c_int32),('no',C.c_int32),('flags',C.c_int32),('r1',C.c_ssize_t),('r2',C.c_ssize_t),('delay',C.c_int32),('a',C.c_int32),('b',C.c_int32),('c',C.c_float),('obj',C.c_void_p),('user',C.c_void_p),('uid',C.c_int32),('ver',C.c_int32),('rep',PF)]
SR=48000
def host(e,op,i,v,p,f): return 2400 if op==1 else SR if op==16 else 128 if op==17 else 0
_h=HM(host)
class Plug:
    def __init__(s,dll):
        s.l=C.CDLL(dll); s.l.VSTPluginMain.restype=C.POINTER(AE); s.e=s.l.VSTPluginMain(_h); s.x=s.e.contents
        s.d(0); s.d(10,f=SR); s.d(11,v=128); s.d(12,v=1)
    def d(s,op,i=0,v=0,p=None,f=0.): return s.x.disp(s.e,op,i,v,p,f)
    def text(s,op,i):
        b=C.create_string_buffer(256); s.d(op,i,0,C.cast(b,C.c_void_p)); return b.value.decode('utf8','replace')
    def names(s): return [s.text(8,i) for i in range(s.x.n)]
    def prog(s,k): s.d(2,v=k); s.d(12,v=0); s.d(12,v=1)
    def progname(s,k):
        b=C.create_string_buffer(256); s.d(29,k,0,C.cast(b,C.c_void_p)); return b.value.decode('utf8','replace')
    def set(s,i,v): s.x.setp(s.e,i,v)
    def get(s,i): return s.x.getp(s.e,i)
    def run(s,x,B=128):
        x=np.ascontiguousarray(x,np.float32); n=x.shape[1]//B*B; y=np.zeros((2,n),np.float32); P=C.POINTER(C.c_float)
        for k in range(0,n,B):
            I=(P*2)(*[x[c,k:].ctypes.data_as(P) for c in(0,1)]); O=(P*2)(*[y[c,k:].ctypes.data_as(P) for c in(0,1)]); s.x.rep(s.e,I,O,B)
        return y
