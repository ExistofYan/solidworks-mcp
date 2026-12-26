# -*- coding: utf-8 -*-
"""不装 SolidWorks，也能看到配方建出来的样子。

用本项目的 MRV 引擎算出整机（78 个零部件）的配方，在开源几何内核 OpenCascade 里逐步执行，
核对每个零件的外形尺寸和实体数，最后导出整机 STEP。

    pip install "cadquery-ocp<8" numpy
    python examples/mrv_reducer/offline_preview.py            # 速比 121
    python examples/mrv_reducer/offline_preview.py 81 200     # 速比 81，最大外径 200

这只是离线预览，不能代替在 SolidWorks 里建模和检查。
"""

import importlib.util
import math
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ENTRY = HERE.parents[1] / "sw_mcp_server.py"
sys.dont_write_bytecode = True
_argv, sys.argv = sys.argv, [str(ENTRY)]
_spec = importlib.util.spec_from_file_location("swmcp_entry", ENTRY)
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)
sys.argv = _argv

from OCP.gp import *
from OCP.BRepBuilderAPI import *
from OCP.BRepPrimAPI import *
from OCP.BRepAlgoAPI import *
from OCP.GC import GC_MakeArcOfCircle
from OCP.GeomAPI import GeomAPI_Interpolate
from OCP.TColgp import TColgp_HArray1OfPnt
from OCP.TopTools import TopTools_ListOfShape
from OCP.TopAbs import *
from OCP.TopoDS import TopoDS
from OCP.BRep import BRep_Builder
from OCP.TopoDS import TopoDS_Compound
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BOPAlgo import *


def cast(n):
    for k in (n, n + "_s"):
        if hasattr(TopoDS, k):
            return getattr(TopoDS, k)


Face_, Wire_ = cast("Face"), cast("Wire")


def st(c, n):
    return getattr(c, n + "_s", None) or getattr(c, n)


def vol(s):
    g = GProp_GProps()
    st(BRepGProp, "VolumeProperties")(s, g)
    return g.Mass()


def bbox(s):
    b = Bnd_Box()
    st(BRepBndLib, "AddOptimal")(s, b)
    return b.Get()


def edges(prims, P):
    """-> list of closed wires. P maps 2D point to gp_Pnt"""
    wires = []
    open_ = []
    for p in prims:
        k = p[0]
        if k == "centerline" or k == "point":
            continue
        if k == "circle":
            c = P(p[1])
            n = P.n
            wires.append(BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(c, n), p[2])).Edge()).Wire())
            continue
        if k == "spline":
            pts = p[1]
            a = TColgp_HArray1OfPnt(1, len(pts))
            for i, q in enumerate(pts):
                a.SetValue(i + 1, P(q))
            it = GeomAPI_Interpolate(a, bool(p[2]), 1e-7)
            it.Perform()
            e = BRepBuilderAPI_MakeEdge(it.Curve()).Edge()
            if p[2]:
                wires.append(BRepBuilderAPI_MakeWire(e).Wire())
                continue
            open_.append((pts[0], pts[-1], e))
            continue
        if k == "line":
            open_.append((p[1], p[2], BRepBuilderAPI_MakeEdge(P(p[1]), P(p[2])).Edge()))
        elif k == "arc3":
            open_.append((p[1], p[2], BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(P(p[1]), P(p[3]), P(p[2])).Value()).Edge()))
        else:
            raise ValueError(k)
    near = lambda a, b: math.dist(a, b) < 2e-3
    while open_:
        s, e, ed = open_.pop(0)
        mk = BRepBuilderAPI_MakeWire(ed)
        while not near(s, e):
            for i, (a, b, x) in enumerate(open_):
                if near(a, e) or near(b, e):

                    mk.Add(x)
                    assert mk.IsDone(), "wire"
                    e = b if near(a, e) else a
                    open_.pop(i)
                    break
            else:
                raise ValueError("open contour")
        wires.append(mk.Wire())
    return wires


def area(w):
    f = BRepBuilderAPI_MakeFace(w, True)
    g = GProp_GProps()
    st(BRepGProp, "SurfaceProperties")(f.Face(), g)
    return abs(g.Mass()), f.Face()


def faces(wires):
    """largest contour containing others = outer; others holes. handles several disjoint outers"""
    it = []
    for w in wires:
        a, f = area(w)
        b = bbox(f)
        it.append((a, w, f, b))
    it.sort(key=lambda t: -t[0])
    outs = []

    def inside(b, B):
        return all(b[i] >= B[i] - 1e-4 for i in range(3)) and all(b[i] <= B[i] + 1e-4 for i in range(3, 6))

    for a, w, f, b in it:
        for o in outs:
            if inside(b, o["b"]):
                o["h"].append(w)
                break
        else:
            outs.append({"w": w, "b": b, "h": [], "f": f})
    res = []
    for o in outs:
        sh = o["f"]
        if o["h"]:
            tools = [area(w)[1] for w in o["h"]]
            sh = boo(BRepAlgoAPI_Cut, sh, tools)
        res.append(sh)
    return res


def boo(cls, a, tools):
    A, B = TopTools_ListOfShape(), TopTools_ListOfShape()
    A.Append(a)
    [B.Append(t) for t in tools]
    o = cls()
    o.SetArguments(A)
    o.SetTools(B)
    o.SetRunParallel(True)
    o.SetFuzzyValue(1e-5)
    o.Build()
    assert o.IsDone()
    return o.Shape()


PITCH = {3: 0.5, 4: 0.7, 5: 0.8, 6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75}


class Pl:
    def __init__(s, base, off=0):
        s.base, s.off = base, off
        s.n = gp_Dir(0, 1, 0) if base == "Top" else gp_Dir(0, 0, 1)

    def __call__(s, q):
        return gp_Pnt(q[0], s.off, q[1]) if s.base == "Top" else gp_Pnt(q[0], q[1], s.off)


def run(ops):
    planes = {"Top": Pl("Top"), "Front": Pl("Front")}
    sk = {}
    bodies = []  # [name,shape]
    look = {}
    part_look = None

    def fuse(name, s, merge=True):
        if bodies and merge:
            bodies[0][1] = boo(BRepAlgoAPI_Fuse, bodies[0][1], [s])
        else:
            bodies.append([name, s])

    for o in ops:
        k = o["op"]
        if k == "plane":
            planes[o["id"]] = Pl(o["base"], o["offset"])
        elif k == "sketch":
            pr = [q for e in o["entities"] for q in m.expand_entity(e)]
            P = planes[o["on"]]
            sk[o["id"]] = (faces(edges(pr, P)), P)
        elif k in ("revolve",):
            fs, _ = sk[o["sketch"]]
            s = BRepPrimAPI_MakeRevol(fs[0], gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0))).Shape()
            if vol(s) < 0:
                s = s.Reversed()
            if o.get("cut"):
                bodies[0][1] = boo(BRepAlgoAPI_Cut, bodies[0][1], [s])
            else:
                fuse(o["id"], s, o.get("merge", True))
        elif k == "extrude":
            fs, _ = sk[o["sketch"]]
            for i, f in enumerate(fs):
                s = BRepPrimAPI_MakePrism(f, gp_Vec(0, o["depth"], 0)).Shape()
                s = s if vol(s) > 0 else s.Reversed()
                fuse(o["id"], s, o.get("merge", True))
        elif k == "cut":
            fs, P = sk[o["sketch"]]

            def tool(d):
                r = []
                for f in fs:
                    s = BRepPrimAPI_MakePrism(f, gp_Vec(0, d, 0)).Shape()
                    r.append(s if vol(s) > 0 else s.Reversed())
                return r

            if o.get("end") == "through_all":
                t = tool(500) + tool(-500)
                bodies[0][1] = boo(BRepAlgoAPI_Cut, boo(BRepAlgoAPI_Cut, bodies[0][1], tool(500)), tool(-500))
            else:
                v0 = vol(bodies[0][1])
                c = [boo(BRepAlgoAPI_Cut, bodies[0][1], tool(s * o["depth"])) for s in (1, -1)]
                bodies[0][1] = min(c, key=vol)
                assert vol(bodies[0][1]) < v0 - 1e-3, o
        elif k == "balls":
            for i in range(o["count"]):
                a = 2 * math.pi * i / o["count"]
                bodies.append(
                    [
                        o["id"],
                        BRepPrimAPI_MakeSphere(gp_Pnt(o["pcd"] / 2 * math.cos(a), o["y"], o["pcd"] / 2 * math.sin(a)), o["diameter"] / 2).Shape(),
                    ]
                )
        elif k == "appearance":
            if o["target"] == "part":
                part_look = o["name"]
            else:
                look[o["target"]["feature"]] = o["name"]
        elif k == "thread" and not o.get("external") and o.get("axis") == "Y":
            d = float(str(o["size"]).lstrip("M").split("x")[0])
            P_ = PITCH.get(d, d / 6)
            pts = o.get("points") or [
                [
                    o["pcd"] / 2 * math.cos(math.radians(o.get("start_angle", 0) + 360 * i / o["count"])),
                    o["pcd"] / 2 * math.sin(math.radians(o.get("start_angle", 0) + 360 * i / o["count"])),
                ]
                for i in range(o["count"])
            ]
            y0 = o["at"]
            L = o.get("depth") or 10
            up = sum(1 for _ in [0] if y0 < 1)  # grooves go into the material
            sg = 1 if up else -1
            n = int(L / P_)
            r0 = d / 2 - 0.55 * P_ - 0.05
            z = [(r0, 0.0)]
            for i in range(n):
                z += [(r0, (i + 0.06) * P_), (d / 2, (i + 0.44) * P_), (d / 2, (i + 0.56) * P_), (r0, (i + 0.94) * P_)]
            z += [(r0, n * P_), (0, n * P_), (0, 0.0)]
            tools = []
            for x, zz in pts:
                w = BRepBuilderAPI_MakePolygon()
                for r, h in z:
                    w.Add(gp_Pnt(x + r, y0 + sg * h, zz))
                w.Close()
                t = BRepPrimAPI_MakeRevol(BRepBuilderAPI_MakeFace(w.Wire()).Face(), gp_Ax1(gp_Pnt(x, 0, zz), gp_Dir(0, 1, 0))).Shape()
                tools.append(t if vol(t) > 0 else t.Reversed())
            bodies[0][1] = boo(BRepAlgoAPI_Cut, bodies[0][1], tools)
        elif k in ("color", "material", "axis", "coordsys", "hole_axes", "thread"):
            pass
        else:
            raise ValueError(k)
    return [(n, look.get(n, part_look), s) for n, s in bodies]


def place(s, rot, pos):
    t = gp_Trsf()
    t.SetValues(rot[0], rot[1], rot[2], pos[0], rot[3], rot[4], rot[5], pos[1], rot[6], rot[7], rot[8], pos[2])
    return BRepBuilderAPI_Transform(s, t, True).Shape()


def main():
    params = {"topology": "rv", "ratio": float(sys.argv[1]) if len(sys.argv) > 1 else 121, "input_gear": True}
    if len(sys.argv) > 2:
        params["max_od"] = float(sys.argv[2])
    res = m.rv_engineer(params)
    bad = [c["name"] for c in res["checks"] if not c["ok"]]
    print(f"设计校核 {len(res['checks'])} 项，不通过 {len(bad)} 项 {bad}")
    parts, layout, shapes, wrong = m.rv_parts(res), m.rv_layout(res), {}, 0
    for p in parts:
        t = time.time()
        ops = p.get("ops") or [{"op": "template", "name": p["library_kind"], **p["params"]}]
        bodies = run(m.normalize_ops(ops))
        box = np.array([bbox(s) for _, _, s in bodies])
        size = (box[:, 3:].max(0) - box[:, :3].min(0)).round(2).tolist()
        want = p.get("expect") or {}
        ok = (not want.get("size_mm") or all(a <= b + 0.06 for a, b in zip(size, want["size_mm"]))) and want.get("bodies", len(bodies)) == len(bodies)
        wrong += not ok
        shapes[p["id"]] = bodies
        print(f"  {'ok ' if ok else 'NG '} {p['id']:3} {p['name']}  {size} mm  实体 {len(bodies)}  {time.time() - t:.1f} 秒")
    whole, b = TopoDS_Compound(), BRep_Builder()
    b.MakeCompound(whole)
    for q in layout:
        for _, _, s in shapes[q["part"]]:
            b.Add(whole, place(s, q["rot"], q["pos"]))
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    w = STEPControl_Writer()
    w.Transfer(whole, STEPControl_AsIs)
    out = HERE / "mrv_reducer.step"
    w.Write(str(out))
    print(f"整机 {len(layout)} 个零部件、{sum(len(shapes[q['part']]) for q in layout)} 个实体 -> {out}")
    return 1 if wrong or bad else 0


if __name__ == "__main__":
    sys.exit(main())
