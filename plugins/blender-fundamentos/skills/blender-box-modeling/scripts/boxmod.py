"""boxmod - bmesh helpers for half-mesh box modeling (Mirror X + Subsurf), Blender 5.x.

Library only (no CLI). Import from a sibling script:
    sys.path.insert(0, os.path.dirname(__file__)); import boxmod as bm

Conventions
- Every coordinate is in the object's LOCAL space. Symmetry plane is x=0; the
  worked half is +X. The object origin must sit on the plane (x=0).
- Nothing here uses bpy.ops or edit mode: data is read with bmesh.new() /
  from_mesh() and written back with to_mesh(); the object must be in OBJECT mode.
- After every geometry op: no vert has x<0, verts with |x|<EPS are pinned to 0
  and faces lying entirely on x=0 (internal walls) are removed.
- bbox = ((xmin, ymin, zmin), (xmax, ymax, zmax)); None = no filter.
- Face indices returned by an op are valid only until the next op that deletes faces; to chain
  operations on "the arm" tag it with tag_part() and select by name (part=...) instead.
- Parts: integer face attribute "part" (0 = untagged) + obj["bm_parts"] (JSON name -> id).
  extrude / inset / loop_cut propagate it to the faces they create.
"""
import contextlib
import json
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

EPS = 1e-4
SEAM_TOL = 0.002  # verts closer than this to x=0 but not on it never merge with the mirror

_AXES = {"X": 0, "Y": 1, "Z": 2}


# --------------------------------------------------------------------------- internals
@contextlib.contextmanager
def _bm(obj, write=True):
    """bmesh of obj.data; written back on clean exit when write=True."""
    if obj is None or obj.type != "MESH":
        raise ValueError(f"expected a MESH object, got {obj!r}")
    if obj.mode != "OBJECT":
        raise ValueError(f"object {obj.name!r} must be in OBJECT mode (is {obj.mode})")
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    try:
        yield bm
        if write:
            bm.to_mesh(me)
            me.update()
    finally:
        bm.free()


def _in_bbox(co, bbox, tol=EPS):
    if bbox is None:
        return True
    (x0, y0, z0), (x1, y1, z1) = bbox
    return (x0 - tol <= co.x <= x1 + tol and y0 - tol <= co.y <= y1 + tol
            and z0 - tol <= co.z <= z1 + tol)


def _check_bbox(bbox):
    if bbox is None:
        return None
    lo, hi = bbox
    if len(lo) != 3 or len(hi) != 3:
        raise ValueError(f"bbox must be ((xmin,ymin,zmin),(xmax,ymax,zmax)), got {bbox!r}")
    return ((min(lo[0], hi[0]), min(lo[1], hi[1]), min(lo[2], hi[2])),
            (max(lo[0], hi[0]), max(lo[1], hi[1]), max(lo[2], hi[2])))


def _axis(axis):
    a = str(axis).upper()
    if a not in _AXES:
        raise ValueError(f"axis must be 'X', 'Y' or 'Z', got {axis!r}")
    return _AXES[a]


def _clamp_x(bm, verts=None):
    """No x<0; |x|<EPS -> 0."""
    for v in (bm.verts if verts is None else verts):
        if v.is_valid and (v.co.x < 0.0 or abs(v.co.x) < EPS):
            v.co.x = 0.0


def _drop_loose(bm):
    edges = [e for e in bm.edges if not e.link_faces]
    if edges:
        bmesh.ops.delete(bm, geom=edges, context="EDGES")
    verts = [v for v in bm.verts if not v.link_edges]
    if verts:
        bmesh.ops.delete(bm, geom=verts, context="VERTS")


def _center_faces(bm, tol=EPS):
    return [f for f in bm.faces if all(abs(v.co.x) < tol for v in f.verts)]


def _drop_center_faces(bm, tol=EPS):
    """Delete faces lying on x=0 (internal after mirroring) without leaving loose geometry."""
    cf = _center_faces(bm, tol)
    if cf:
        bmesh.ops.delete(bm, geom=cf, context="FACES_ONLY")
        _drop_loose(bm)
    return len(cf)


def _finish(bm):
    _clamp_x(bm)
    _drop_center_faces(bm)
    _drop_loose(bm)  # always: region extrusions leave wire edges that make the mesh non-manifold
    bm.verts.index_update()
    bm.edges.index_update()
    bm.faces.index_update()


def _geom_of_faces(faces):
    verts = {v for f in faces for v in f.verts}
    edges = {e for f in faces for e in f.edges}
    return list(verts) + list(edges) + list(faces)


def _vec3(v, name):
    if len(v) != 3:
        raise ValueError(f"{name} must have 3 components, got {v!r}")
    return Vector(v)


PART_ATTR = "part"


def _parts(obj):
    try:
        return json.loads(obj.get("bm_parts", "{}"))
    except (TypeError, ValueError):
        return {}


def _part_id(obj, part, create=False):
    d = _parts(obj)
    if part in d:
        return d[part]
    if not create:
        raise ValueError(f"unknown part {part!r}; known: {sorted(d)}")
    d[part] = max(d.values(), default=0) + 1
    obj["bm_parts"] = json.dumps(d)
    return d[part]


def _part_layer(bm):
    return bm.faces.layers.int.get(PART_ATTR) or bm.faces.layers.int.new(PART_ATTR)


def _part_faces(obj, bm, part):
    """BMFaces tagged `part` (name)."""
    pid = _part_id(obj, part)
    lay = _part_layer(bm)
    return [f for f in bm.faces if f[lay] == pid]


def _part_verts(obj, bm, part):
    faces = _part_faces(obj, bm, part)
    if not faces:
        raise ValueError(f"part {part!r} has no faces")
    return list({v for f in faces for v in f.verts})


def tag_part(obj, face_indices, name):
    """Tag faces (by index) as part `name`; returns the part id."""
    pid = _part_id(obj, name, create=True)
    with _bm(obj) as bm:
        lay = _part_layer(bm)
        bm.faces.ensure_lookup_table()
        n = len(bm.faces)
        for i in face_indices:
            if not 0 <= i < n:
                raise ValueError(f"face index {i} out of range (0..{n - 1})")
            bm.faces[i][lay] = pid
    return pid


def faces_of(obj, name):
    """Indices of the faces tagged `name`."""
    pid = _part_id(obj, name)
    attr = obj.data.attributes.get(PART_ATTR)
    if attr is None:
        return []
    return [i for i, d in enumerate(attr.data) if d.value == pid]


def verts_of(obj, name):
    """Sorted vertex indices of the faces tagged `name`."""
    me = obj.data
    return sorted({v for i in faces_of(obj, name) for v in me.polygons[i].vertices})


def _faces_by_index(bm, idx):
    bm.faces.ensure_lookup_table()
    n = len(bm.faces)
    out = []
    for i in idx:
        if not 0 <= i < n:
            raise ValueError(f"face index {i} out of range (0..{n - 1})")
        out.append(bm.faces[i])
    if not out:
        raise ValueError("empty face_indices")
    return out


# --------------------------------------------------------------------------- creation
def new_half_cube(name="Body", size=(0.6, 0.35, 0.7), location=(0, 0, 1.0)):
    """Box of total `size` centered at `location`, cut at x=0, -X half removed.

    Adds Mirror (X, clip, merge 0.001) then Subsurf (levels 1, render 2).
    """
    size = _vec3(size, "size")
    loc = _vec3(location, "location")
    if abs(loc.x) > EPS:
        raise ValueError(f"location.x must be 0 (symmetry plane), got {loc.x}")
    if min(size) <= 0:
        raise ValueError(f"size must be positive, got {tuple(size)}")
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    try:
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.LocRotScale(loc, None, size))
        bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                               dist=EPS, plane_co=(0, 0, 0), plane_no=(1, 0, 0),
                               clear_inner=True)
        _finish(bm)
        bm.to_mesh(me)
    finally:
        bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    mir = obj.modifiers.new("Mirror", "MIRROR")
    mir.use_axis = (True, False, False)
    mir.use_clip = True
    mir.use_mirror_merge = True
    mir.merge_threshold = 0.001
    sub = obj.modifiers.new("Subdivision", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 2
    return obj


# --------------------------------------------------------------------------- selection
def pick_faces(bm, normal=None, min_dot=0.9, bbox=None):
    """Faces whose normal·normal >= min_dot and/or whose center lies in bbox."""
    bbox = _check_bbox(bbox)
    n = None
    if normal is not None:
        n = _vec3(normal, "normal")
        if n.length < 1e-9:
            raise ValueError("normal must be non-zero")
        n.normalize()
    bm.normal_update()
    out = []
    for f in bm.faces:
        if n is not None and f.normal.dot(n) < min_dot:
            continue
        if not _in_bbox(f.calc_center_median(), bbox):
            continue
        out.append(f)
    return out


def pick_verts(bm, bbox):
    bbox = _check_bbox(bbox)
    return [v for v in bm.verts if _in_bbox(v.co, bbox)]


def _no_faces(bbox, normal):
    return ValueError(f"no faces matched bbox {bbox} normal {normal}")


# --------------------------------------------------------------------------- operations
def loop_cut(obj, axis, positions, bbox=None, part=None):
    """Ctrl+R equivalent: bisect at `positions` along axis; only faces whose center is in bbox.

    The bbox must enclose the WHOLE ring the plane crosses (e.g. the full arm section);
    a partial ring leaves 5-gons on its border. Check stats(obj)["non_quads"] after.
    part=name additionally restricts the cut to the faces of that part (new faces keep the tag).
    Returns the number of new edges.
    """
    ai = _axis(axis)
    bbox = _check_bbox(bbox)
    if isinstance(positions, (int, float)):
        positions = [positions]
    positions = list(positions)
    if not positions:
        raise ValueError("positions is empty")
    no = Vector((1.0 if ai == 0 else 0.0, 1.0 if ai == 1 else 0.0, 1.0 if ai == 2 else 0.0))
    with _bm(obj) as bm:
        before = len(bm.edges)
        for pos in positions:
            faces = pick_faces(bm, bbox=bbox)
            if part is not None:
                pf = set(_part_faces(obj, bm, part))
                faces = [f for f in faces if f in pf]
            if not faces:
                raise _no_faces(bbox, None)
            bmesh.ops.bisect_plane(bm, geom=_geom_of_faces(faces), dist=EPS,
                                   plane_co=no * float(pos), plane_no=no)
        _finish(bm)
        return len(bm.edges) - before


def _tag_new(obj, bm, before, part):
    """Tag every face that did not exist in `before` as `part` (no-op when part is None)."""
    if part is None:
        return
    pid = _part_id(obj, part, create=True)
    lay = _part_layer(bm)
    for f in bm.faces:
        if f not in before:
            f[lay] = pid


def _extrude_faces(bm, faces, off, segments, scale):
    """Region extrude of `faces` by `off` in `segments` steps; returns the final cap BMFaces."""
    for _ in range(segments):
        ret = bmesh.ops.extrude_face_region(bm, geom=faces)
        new = ret["geom"]
        nverts = [g for g in new if isinstance(g, bmesh.types.BMVert)]
        nfaces = [g for g in new if isinstance(g, bmesh.types.BMFace)]
        old = [f for f in faces if f.is_valid]
        if old:  # originals are interior now (they closed the base of the extrusion)
            bmesh.ops.delete(bm, geom=old, context="FACES_ONLY")
        bmesh.ops.translate(bm, verts=nverts, vec=off / segments)
        faces = nfaces
    if scale != 1.0:
        cverts = list({v for f in faces for v in f.verts})
        c = sum((v.co for v in cverts), Vector()) / len(cverts)
        if any(abs(v.co.x) < EPS for v in cverts):
            c.x = 0.0
        for v in cverts:
            v.co = c + (v.co - c) * scale
    return faces


def _segments(segments):
    segments = int(segments)
    if segments < 1:
        raise ValueError("segments must be >= 1")
    return segments


def _hull_area(pts):
    """Area of the 2D convex hull (monotone chain)."""
    pts = sorted(set(pts))
    if len(pts) < 3:
        return 0.0

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    h = lo[:-1] + up[:-1]
    return abs(sum(h[i][0] * h[(i + 1) % len(h)][1] - h[(i + 1) % len(h)][0] * h[i][1]
                   for i in range(len(h)))) / 2


def _check_simple_region(bm, faces):
    """Raise ValueError when a face region is a bad extrusion candidate.

    Bad = not connected through edges, normals too spread (min dot with the mean normal < 0.5),
    or concave (L shape: reflex boundary corner, or convex-hull/area ratio > 1.3 in the mean
    plane). Pass allow_nonconvex=True to extrude anyway.
    """
    if len(faces) <= 1:
        return
    fs = set(faces)
    seen, stack = {faces[0]}, [faces[0]]
    while stack:
        f = stack.pop()
        for e in f.edges:
            for g in e.link_faces:
                if g in fs and g not in seen:
                    seen.add(g)
                    stack.append(g)
    hint = ("split the region into simple pieces (one extrude each) or select by part; "
            "allow_nonconvex=True overrides")
    if len(seen) != len(fs):
        raise ValueError(f"extrude region is not connected ({len(fs) - len(seen)} faces apart): {hint}")
    bm.normal_update()
    n = sum((f.normal for f in faces), Vector())
    if n.length < 1e-9:
        raise ValueError(f"extrude region faces point in opposing directions: {hint}")
    n.normalize()
    mind = min(f.normal.dot(n) for f in faces)
    if mind < 0.5:
        raise ValueError(f"extrude region normals are too spread (min dot {mind:.2f} < 0.5, it wraps "
                         f"around a corner): {hint}")
    # reflex corner on the boundary: PROJECTED (mean plane) angle sum of the region faces > 180 deg.
    # Projecting keeps a surface that is merely curved (boot waist, belly) from looking concave.
    u = n.cross(Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((1, 0, 0))).normalized()
    w = n.cross(u)

    def ang(lp):
        v0 = lp.vert.co
        a_, b_ = lp.link_loop_prev.vert.co - v0, lp.link_loop_next.vert.co - v0
        a2, b2 = math.atan2(a_.dot(w), a_.dot(u)), math.atan2(b_.dot(w), b_.dot(u))
        d = abs(a2 - b2)
        return 2 * math.pi - d if d > math.pi else d
    for v in {v for f in faces for v in f.verts}:
        loops = [lp for lp in v.link_loops if lp.face in fs]
        if len(loops) == len([e for e in v.link_edges if any(g in fs for g in e.link_faces)]):
            continue  # interior vertex (every edge touches the region on both sides)
        if sum(ang(lp) for lp in loops) > math.pi + 0.35:
            raise ValueError(f"extrude region is concave (L shape) near {tuple(round(c, 3) for c in v.co)}: {hint}")
    # convex-hull / area ratio in the mean plane (mirrored when the region touches x=0)
    verts = {v for f in faces for v in f.verts}
    pts = [(v.co.dot(u), v.co.dot(w)) for v in verts]
    area = sum(f.calc_area() * abs(f.normal.dot(n)) for f in faces)
    if any(abs(v.co.x) < EPS for v in verts):
        pts += [((v.co * 1).dot(u) - 2 * v.co.x * u.x, (v.co).dot(w) - 2 * v.co.x * w.x)
                for v in verts]
        area *= 2
    ratio = _hull_area(pts) / area if area > 1e-12 else 1.0
    if ratio > 1.3:
        raise ValueError(f"extrude region is concave (hull/area {ratio:.2f} > 1.3): {hint}")


def _orient_new(bm, new_faces):
    """Make the winding of new faces agree with the pre-existing neighbors (BFS from them).

    Returns the number of non-contiguous manifold edges left around the new faces.
    """
    new = {f for f in new_faces if f.is_valid}
    done, queue = set(), []

    def other(e, f):
        return next((g for g in e.link_faces if g is not f), None)
    for f in new:
        for e in f.edges:
            if e.is_manifold:
                g = other(e, f)
                if g is not None and g not in new:
                    if not e.is_contiguous:
                        f.normal_flip()
                    done.add(f)
                    queue.append(f)
                    break
    while queue:
        f = queue.pop()
        for e in f.edges:
            if e.is_manifold:
                g = other(e, f)
                if g in new and g not in done:
                    if not e.is_contiguous:
                        g.normal_flip()
                    done.add(g)
                    queue.append(g)
    bm.normal_update()
    return sum(1 for f in new for e in f.edges if e.is_manifold and not e.is_contiguous)


def _flipped_count(me):
    """Manifold edges whose two faces have inconsistent winding (flipped normals)."""
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        return sum(1 for e in bm.edges if e.is_manifold and not e.is_contiguous)
    finally:
        bm.free()


def extrude_idx(obj, face_indices, offset, segments=1, scale=1.0, part=None,
                allow_nonconvex=False):
    """Extrude the faces given by index as one region (see extrude()).

    offset: 3-tuple (total translation) or a float (distance along the mean face normal).
    part=name tags every face the extrusion creates (walls + cap) as that part.
    The region must be simple (connected, normals within ~60 deg of their mean, not L-shaped);
    otherwise ValueError, unless allow_nonconvex=True. Afterwards the winding of the new faces
    is re-oriented to match their neighbors and checked (0 flipped edges).
    Returns the indices of the final cap faces.
    """
    segments = _segments(segments)
    with _bm(obj) as bm:
        before = set(bm.faces)
        faces = _faces_by_index(bm, face_indices)
        if not allow_nonconvex:
            _check_simple_region(bm, faces)
        if isinstance(offset, (int, float)):
            bm.normal_update()
            n = sum((f.normal for f in faces), Vector())
            if n.length < 1e-9:
                raise ValueError("faces have no common direction; pass a 3-tuple offset")
            off = n.normalized() * float(offset)
        else:
            off = _vec3(offset, "offset")
        caps = _extrude_faces(bm, faces, off, segments, scale)
        _tag_new(obj, bm, before, part)
        bad = _orient_new(bm, [f for f in bm.faces if f not in before])
        if bad:
            raise ValueError(f"extrude left {bad} flipped edges; use simpler regions")
        _finish(bm)
        return [f.index for f in caps if f.is_valid]


def extrude(obj, faces_bbox, normal, offset, segments=1, scale=1.0, part=None,
            allow_nonconvex=False):
    """Extrude the faces facing `normal` inside faces_bbox as one region.

    offset: 3-tuple (total translation) or a float (distance along normal).
    segments > 1 creates intermediate loops (elbow/knee). scale shrinks/grows the
    final cap around its centroid (x forced to 0 when the cap touches the plane).
    Region checks and winding fix as in extrude_idx (allow_nonconvex=True to skip the checks).
    Returns the indices of the final cap faces.
    """
    faces_bbox = _check_bbox(faces_bbox)
    n = _vec3(normal, "normal")
    if n.length < 1e-9:
        raise ValueError("normal must be non-zero")
    n.normalize()
    off = n * float(offset) if isinstance(offset, (int, float)) else _vec3(offset, "offset")
    segments = _segments(segments)
    with _bm(obj) as bm:
        before = set(bm.faces)
        faces = pick_faces(bm, n, bbox=faces_bbox)
        if not faces:
            raise _no_faces(faces_bbox, tuple(n))
        if not allow_nonconvex:
            _check_simple_region(bm, faces)
        caps = _extrude_faces(bm, faces, off, segments, scale)
        _tag_new(obj, bm, before, part)
        bad = _orient_new(bm, [f for f in bm.faces if f not in before])
        if bad:
            raise ValueError(f"extrude left {bad} flipped edges; use simpler regions")
        _finish(bm)
        return [f.index for f in caps if f.is_valid]


def _inset_faces(bm, faces, thickness, depth):
    bmesh.ops.inset_region(bm, faces=faces, thickness=float(thickness), depth=float(depth),
                           use_even_offset=True, use_boundary=False)
    return faces  # the original faces become the inner faces


def inset_idx(obj, face_indices, thickness, depth=0.0, part=None):
    """Inset region of the faces given by index (mesh boundary, i.e. x=0, is not inset).

    Returns the indices of the INNER faces (the ring faces are new and keep the part tag).
    """
    with _bm(obj) as bm:
        before = set(bm.faces)
        inner = _inset_faces(bm, _faces_by_index(bm, face_indices), thickness, depth)
        _tag_new(obj, bm, before, part)
        _finish(bm)
        return [f.index for f in inner if f.is_valid]


def inset(obj, faces_bbox, normal, thickness, depth=0.0, part=None):
    """Inset region of the faces picked by normal + bbox. Returns the INNER face indices."""
    faces_bbox = _check_bbox(faces_bbox)
    with _bm(obj) as bm:
        before = set(bm.faces)
        faces = pick_faces(bm, normal, bbox=faces_bbox)
        if not faces:
            raise _no_faces(faces_bbox, normal)
        inner = _inset_faces(bm, faces, thickness, depth)
        _tag_new(obj, bm, before, part)
        _finish(bm)
        return [f.index for f in inner if f.is_valid]


def select_faces(obj, part=None, normal=None, min_dot=0.9, bbox=None):
    """Indices of faces matching ALL given filters (part name, normal direction, center in bbox)."""
    bbox = _check_bbox(bbox)
    with _bm(obj, write=False) as bm:
        faces = pick_faces(bm, normal, min_dot=min_dot, bbox=bbox)
        if part is not None:
            pf = set(_part_faces(obj, bm, part))
            faces = [f for f in faces if f in pf]
        if not faces:
            raise _no_faces(bbox, normal)
        return [f.index for f in faces]


def _remap_extent(verts, targets):
    """Linearly remap the extent of `verts` along each axis in targets {"x": (lo, hi), ...}."""
    on_plane = {v for v in verts if abs(v.co.x) < EPS}
    for ax, (t0, t1) in targets.items():
        i = "xyz".index(ax)
        a = min(v.co[i] for v in verts)
        c = max(v.co[i] for v in verts)
        for v in verts:
            f = 0.5 if c - a < 1e-9 else (v.co[i] - a) / (c - a)
            v.co[i] = t0 + f * (t1 - t0)
    for v in on_plane:
        v.co.x = 0.0


def fit_faces(obj, face_indices, targets):
    """Remap the extent of the verts of these faces (e.g. an extrusion cap) per axis.

    targets = {"z": (lo, hi), "y": (lo, hi)}; verts on x=0 stay on the plane.
    """
    with _bm(obj) as bm:
        verts = list({v for f in _faces_by_index(bm, face_indices) for v in f.verts})
        _remap_extent(verts, targets)
        _finish(bm)
        return len(verts)


def fit_ring(obj, axis, value, targets, part=None, bbox=None, tol=0.002):
    """Remap the extent of the ring of verts with coordinate `axis`=value (+-tol).

    Select further with part (name) and/or bbox. See fit_faces for targets.
    """
    ai = _axis(axis)
    bbox = _check_bbox(bbox)
    with _bm(obj) as bm:
        verts = _part_verts(obj, bm, part) if part is not None else list(bm.verts)
        verts = [v for v in verts if abs(v.co[ai] - value) <= tol and _in_bbox(v.co, bbox)]
        if not verts:
            raise ValueError(f"no verts at {axis}={value} (part={part!r}, bbox={bbox})")
        _remap_extent(verts, targets)
        _finish(bm)
        return len(verts)


def set_coord(obj, axis, value, bbox=None, part=None):
    """Set one coordinate of every vert in bbox / part."""
    ai = _axis(axis)
    bbox = _check_bbox(bbox)
    with _bm(obj) as bm:
        verts = _part_verts(obj, bm, part) if part is not None else list(bm.verts)
        verts = [v for v in verts if _in_bbox(v.co, bbox)]
        if not verts:
            raise ValueError(f"no verts matched (part={part!r}, bbox={bbox})")
        for v in verts:
            v.co[ai] = value
        _finish(bm)
        return len(verts)


def _select_verts(obj, bm, bbox, part):
    if part is not None:
        verts = _part_verts(obj, bm, part)
    elif bbox is not None:
        verts = list(bm.verts)
    else:
        raise ValueError("give a bbox and/or a part")
    bbox = _check_bbox(bbox)
    return [v for v in verts if _in_bbox(v.co, bbox)]


def move_verts(obj, bbox, offset, part=None):
    """Translate verts in bbox and/or part; verts on x=0 stay on the plane, none goes below 0."""
    off = _vec3(offset, "offset")
    with _bm(obj) as bm:
        verts = _select_verts(obj, bm, bbox, part)
        if not verts:
            raise ValueError(f"no verts matched (bbox={bbox}, part={part!r})")
        for v in verts:
            on_plane = abs(v.co.x) < EPS
            v.co += off
            if on_plane:
                v.co.x = 0.0
        _finish(bm)
        return len(verts)


def scale_verts(obj, bbox, factor, center=None, part=None):
    """Scale verts in bbox and/or part by factor (float or xyz tuple) around center.

    center=None -> centroid of the verts, with x=0 if any of them is on the plane.
    """
    fac = Vector((factor,) * 3) if isinstance(factor, (int, float)) else _vec3(factor, "factor")
    with _bm(obj) as bm:
        verts = _select_verts(obj, bm, bbox, part)
        if not verts:
            raise ValueError(f"no verts matched (bbox={bbox}, part={part!r})")
        if center is None:
            c = sum((v.co for v in verts), Vector()) / len(verts)
            if any(abs(v.co.x) < EPS for v in verts):
                c.x = 0.0
        else:
            c = _vec3(center, "center")
        for v in verts:
            on_plane = abs(v.co.x) < EPS
            d = v.co - c
            v.co = c + Vector((d.x * fac.x, d.y * fac.y, d.z * fac.z))
            if on_plane:
                v.co.x = 0.0
        _finish(bm)
        return len(verts)


def _rot_matrix(axis, angle_deg):
    return Matrix.Rotation(math.radians(angle_deg), 3, "XYZ"[_axis(axis)])


def rotate_part(obj, part, axis, angle_deg, pivot=None):
    """Rotate the verts of a part about the X|Y|Z axis through `pivot` (default: its centroid).

    A part that touches x=0 may only rotate about X (the mirror plane must stay a plane);
    rotating anything below x=0 raises ValueError. Verts shared with other parts move too.
    """
    ai = _axis(axis)
    R = _rot_matrix(axis, angle_deg)
    with _bm(obj) as bm:
        verts = _part_verts(obj, bm, part)
        if ai != 0 and any(abs(v.co.x) < EPS for v in verts):
            raise ValueError(f"part {part!r} touches the mirror plane x=0: only rotation about X "
                             f"keeps it centered (got axis {axis}); split the part or use axis X")
        c = (sum((v.co for v in verts), Vector()) / len(verts)) if pivot is None \
            else _vec3(pivot, "pivot")
        for v in verts:
            v.co = c + R @ (v.co - c)
        if any(v.co.x < -EPS for v in verts):
            raise ValueError(f"rotation of {part!r} would push verts below x=0; pick another pivot")
        _finish(bm)
        return len(verts)


def bend_cap(obj, face_idx, axis, angle_deg, pivot="edge"):
    """Rotate an extrusion cap rigidly about the `axis` direction (X|Y|Z) to bend a limb.

    pivot="edge": the axis passes through the cap's inner edge (the side toward which it turns),
    like a hinge, so the cap never collapses and keeps its area; "center": through the centroid.
    Typical use (horseshoe, tentacle): repeat extrude_idx(cap, <float distance>) + bend_cap(cap, ...).
    A cap touching x=0 can only bend about X.
    """
    if pivot not in ("edge", "center"):
        raise ValueError("pivot must be 'edge' or 'center'")
    ai = _axis(axis)
    R = _rot_matrix(axis, angle_deg)
    a = Vector([1.0 if i == ai else 0.0 for i in range(3)])
    with _bm(obj) as bm:
        faces = _faces_by_index(bm, face_idx)
        verts = list({v for f in faces for v in f.verts})
        if ai != 0 and any(abs(v.co.x) < EPS for v in verts):
            raise ValueError("this cap touches the mirror plane x=0: it can only bend about X")
        bm.normal_update()
        n = sum((f.normal for f in faces), Vector()).normalized()
        c = sum((v.co for v in verts), Vector()) / len(verts)
        p = c.copy()
        if pivot == "edge":
            d = a.cross(n)
            if d.length < 1e-6:
                raise ValueError("bend axis is parallel to the cap normal: nothing to bend")
            d.normalize()
            if angle_deg < 0:
                d = -d
            p = c + d * max((v.co - c).dot(d) for v in verts)
        for v in verts:
            v.co = p + R @ (v.co - p)
        if any(v.co.x < -EPS for v in verts):
            raise ValueError("bend would push the cap below x=0")
        _finish(bm)
        return len(verts)


def _rings(obj, bm, ai, part, bbox, tol, skip_shared):
    """Group wall verts into transversal rings along axis index ai. Returns (groups, tol)."""
    verts = _part_verts(obj, bm, part) if part is not None else list(bm.verts)
    verts = [v for v in verts if _in_bbox(v.co, bbox)]
    if part is not None and skip_shared:
        pid, lay = _part_id(obj, part), _part_layer(bm)
        verts = [v for v in verts if all(f[lay] == pid for f in v.link_faces)]
    if not verts:
        raise ValueError(f"no verts to process (part={part!r}, bbox={bbox})")
    if tol is None:
        xs = [v.co for v in bm.verts]
        diag = (Vector(map(max, zip(*xs))) - Vector(map(min, zip(*xs)))).length
        tol = 1e-3 * diag
    # only wall verts: a vert with no edge along `axis` is the interior of a flat cap
    verts = [v for v in verts
             if any(abs(e.other_vert(v).co[ai] - v.co[ai]) > tol for e in v.link_edges)]
    if not verts:
        raise ValueError("no ring verts (no edges along the axis in the selection)")
    verts.sort(key=lambda v: v.co[ai])
    groups, cur = [], [verts[0]]
    for v in verts[1:]:
        if v.co[ai] - cur[-1].co[ai] > tol:
            groups.append(cur)
            cur = []
        cur.append(v)
    groups.append(cur)
    return groups, tol


def _ring_geom(g, ui, vi):
    """(on_plane verts, full vert count, centers, semi axes) of a ring."""
    on_plane = [v for v in g if abs(v.co.x) < EPS]
    full = 2 * (len(g) - len(on_plane)) + len(on_plane) if on_plane else len(g)
    ctr, semi = [], []
    for idx in (ui, vi):
        lo = min(v.co[idx] for v in g)
        hi = max(v.co[idx] for v in g)
        if idx == 0 and on_plane:
            ctr.append(0.0)
            semi.append(hi)
        else:
            ctr.append((lo + hi) / 2)
            semi.append((hi - lo) / 2)
    return on_plane, full, ctr, semi


def _even_ring(g, ui, vi, ctr, semi, open_ring, mode):
    """Respread the verts of one ring evenly (angle or arc length) along their own outline."""
    pts = []
    for v in g:
        dun, dvn = (v.co[ui] - ctr[0]) / semi[0], (v.co[vi] - ctr[1]) / semi[1]
        pts.append((math.atan2(dvn, dun), v.co[ui], v.co[vi], v))
    pts.sort(key=lambda t: t[0])
    k = len(pts)
    P = [(t[1], t[2]) for t in pts]
    ang = [t[0] for t in pts]
    n_t = k - 1 if open_ring else k
    new = []
    if mode == "arc":
        seg = [math.dist(P[i], P[i + 1]) for i in range(k - 1)]
        if not open_ring:
            seg.append(math.dist(P[-1], P[0]))
        total = sum(seg)
        for i in range(k):
            s_t = total * i / n_t
            acc, j = 0.0, 0
            while j < len(seg) - 1 and acc + seg[j] < s_t - 1e-12:
                acc += seg[j]
                j += 1
            t = 0.0 if seg[j] < 1e-12 else min(1.0, max(0.0, (s_t - acc) / seg[j]))
            a_, b_ = P[j], P[(j + 1) % k]
            new.append((a_[0] + (b_[0] - a_[0]) * t, a_[1] + (b_[1] - a_[1]) * t))
    else:
        a0 = ang[0]
        span = (ang[-1] - ang[0]) if open_ring else 2 * math.pi
        angs = ang + ([] if open_ring else [ang[0] + 2 * math.pi])
        for i in range(k):
            th = a0 + span * i / n_t
            j = 0
            while j < len(angs) - 2 and angs[j + 1] < th - 1e-12:
                j += 1
            da = angs[j + 1] - angs[j]
            t = 0.0 if da < 1e-12 else min(1.0, max(0.0, (th - angs[j]) / da))
            a_, b_ = P[j], P[(j + 1) % k]
            new.append((a_[0] + (b_[0] - a_[0]) * t, a_[1] + (b_[1] - a_[1]) * t))
    for t, (u, w) in zip(pts, new):
        t[3].co[ui], t[3].co[vi] = u, w
    if open_ring and ui == 0:  # the two plane verts stay on the plane
        pts[0][3].co.x = 0.0
        pts[-1][3].co.x = 0.0


def even_rings(obj, axis, part=None, bbox=None, mode="angle", tol=None, skip_shared=True):
    """Respread the verts of every transversal ring evenly, keeping each ring's outline.

    mode "angle": equal angles around the ring center; "arc": equal arc length. Rings that touch
    x=0 are open arcs whose two plane verts stay on the plane. Rings with <5 verts are skipped.
    round_sections(even=True) calls this before projecting. Returns {"rings", "verts"}.
    """
    if mode not in ("angle", "arc"):
        raise ValueError("mode must be 'angle' or 'arc'")
    ai = _axis(axis)
    ui, vi = [i for i in range(3) if i != ai]
    bbox = _check_bbox(bbox)
    moved = 0
    with _bm(obj) as bm:
        groups, _ = _rings(obj, bm, ai, part, bbox, tol, skip_shared)
        for g in groups:
            on_plane, full, ctr, semi = _ring_geom(g, ui, vi)
            if len(g) < 5 or min(semi) < 1e-9:
                continue
            _even_ring(g, ui, vi, ctr, semi, bool(on_plane), mode)
            moved += len(g)
        _finish(bm)
    return {"rings": len(groups), "verts": moved}


def _auto_oversize(length, a, b):
    """Subsurf shrinks short/thin segments more: ratio = segment length / section diameter."""
    d = 2 * math.sqrt(max(a * b, 1e-12))
    ratio = length / d
    return 1.22 if ratio < 0.5 else (1.12 if ratio <= 1.5 else 1.06)


def round_sections(obj, axis, part=None, bbox=None, n=2.5, oversize=None, tol=None,
                   skip_shared=True, even=False, even_mode="angle"):
    """Project every transversal ring onto a superellipse |u/a|^n + |v/b|^n = 1 (x oversize).

    Rings = selected verts grouped by their coordinate along `axis` (gap > tol starts a new
    ring); interior verts of flat caps (no edge along `axis`) are left alone.
    Center = bbox midpoint of the ring (x=0 when the ring touches the mirror plane);
    a, b = current half extents on the two remaining axes. Corners move in, mid-edges out
    (n=2 oval, 2.5 solid round, >=4 box). Verts on x=0 stay on x=0; x never goes below 0.
    Select with part (name) and/or bbox. skip_shared (default True) leaves alone the verts that
    also belong to faces of another part (e.g. the arm root ring that sits on the torso).
    oversize=None (default) compensates the Subsurf shrink by proportion: segment length along
    the axis / section diameter < 0.5 (short, ring-like) -> 1.22, 0.5-1.5 -> 1.12, > 1.5 -> 1.06;
    a number forces that value. even=True runs even_rings (even_mode "angle"|"arc") first.
    Returns {"rings", "verts", "warnings", "oversize": [per processed ring]}.
    """
    ai = _axis(axis)
    ui, vi = [i for i in range(3) if i != ai]
    if n <= 0 or (oversize is not None and oversize <= 0):
        raise ValueError("n and oversize must be > 0")
    if even_mode not in ("angle", "arc"):
        raise ValueError("even_mode must be 'angle' or 'arc'")
    bbox = _check_bbox(bbox)
    warnings, used = [], []
    with _bm(obj) as bm:
        groups, _ = _rings(obj, bm, ai, part, bbox, tol, skip_shared)
        length = groups[-1][0].co[ai] - groups[0][0].co[ai]
        moved = 0
        for g in groups:
            on_plane, full, ctr, semi = _ring_geom(g, ui, vi)
            if full <= 4:
                warnings.append(f"ring at {'xyz'[ai]}={g[0].co[ai]:.4f} with {full} verts: add "
                                "longitudinal loops first, rule 18")
                continue
            if min(semi) < 1e-9:
                continue
            if even and len(g) >= 5:
                _even_ring(g, ui, vi, ctr, semi, bool(on_plane), even_mode)
            ov = oversize if oversize is not None else _auto_oversize(length, semi[0], semi[1])
            used.append(round(ov, 3))
            for v in g:
                du, dv = v.co[ui] - ctr[0], v.co[vi] - ctr[1]
                q = (abs(du / semi[0]) ** n + abs(dv / semi[1]) ** n) ** (1.0 / n)
                if q < 1e-9:
                    continue
                sc = ov / q
                v.co[ui] = ctr[0] + du * sc
                v.co[vi] = ctr[1] + dv * sc
                moved += 1
        _finish(bm)
    return {"rings": len(groups), "verts": moved, "warnings": warnings, "oversize": used}


def bulge(obj, center, radius, offset, falloff="smooth", part=None):
    """Proportional-editing push: verts within `radius` of `center` move by offset*f(d/r).

    falloff: smooth 1-(3t^2-2t^3) | sphere sqrt(1-t^2) | linear 1-t. Verts on x=0 stay on x=0.
    Returns the number of verts moved.
    """
    c = _vec3(center, "center")
    off = _vec3(offset, "offset")
    if radius <= 0:
        raise ValueError("radius must be > 0")
    fns = {"smooth": lambda t: 1 - (3 * t * t - 2 * t ** 3),
           "sphere": lambda t: math.sqrt(max(0.0, 1 - t * t)),
           "linear": lambda t: 1 - t}
    if falloff not in fns:
        raise ValueError(f"falloff must be one of {sorted(fns)}")
    f = fns[falloff]
    with _bm(obj) as bm:
        verts = _part_verts(obj, bm, part) if part is not None else list(bm.verts)
        cnt = 0
        for v in verts:
            d = (v.co - c).length
            if d >= radius:
                continue
            on_plane = abs(v.co.x) < EPS
            v.co += off * f(d / radius)
            if on_plane:
                v.co.x = 0.0
            cnt += 1
        if not cnt:
            raise ValueError(f"no verts within radius {radius} of {tuple(c)}")
        _finish(bm)
        return cnt


def smooth(obj, bbox=None, factor=0.5, repeat=2):
    """Smooth Vertices with mirror clipping; verts on x=0 stay on x=0."""
    bbox = _check_bbox(bbox)
    with _bm(obj) as bm:
        verts = pick_verts(bm, bbox) if bbox else list(bm.verts)
        if not verts:
            raise ValueError(f"no verts matched bbox {bbox}")
        pinned = [v for v in verts if abs(v.co.x) < EPS]
        for _ in range(int(repeat)):
            bmesh.ops.smooth_vert(bm, verts=verts, factor=float(factor),
                                  mirror_clip_x=True, mirror_clip_y=False,
                                  mirror_clip_z=False, clip_dist=EPS,
                                  use_axis_x=True, use_axis_y=True, use_axis_z=True)
            for v in pinned:  # the op does not guarantee it: re-pin
                v.co.x = 0.0
        _finish(bm)
        return len(verts)


def add_island(obj, kind="cube", location=(0, 0, 0), size=(0.1, 0.1, 0.1), segments=8,
               part=None):
    """Add a primitive (cube | uvsphere) to the SAME mesh (inherits the modifiers).

    Straddling the plane (|loc.x| < size.x/2): bisected at x=0, -X half and plane faces dropped.
    Off-center: kept whole, but ValueError if its edge is within merge_threshold*5 of x=0.
    part=name tags the new faces. Returns {"faces": [new face indices], "verts": n added}.
    """
    if kind not in ("cube", "uvsphere"):
        raise ValueError(f"kind must be 'cube' or 'uvsphere', got {kind!r}")
    loc = _vec3(location, "location")
    size = _vec3(size, "size")
    if min(size) <= 0:
        raise ValueError(f"size must be positive, got {tuple(size)}")
    thr = 0.001
    for m in obj.modifiers:
        if m.type == "MIRROR":
            thr = m.merge_threshold
            break
    straddle = abs(loc.x) < size.x / 2
    if not straddle:
        if loc.x < 0:
            raise ValueError(f"island entirely on -X side (x={loc.x}); work on +X")
        if loc.x - size.x / 2 <= thr * 5:
            raise ValueError(
                f"island edge at x={loc.x - size.x / 2:.5f} is within {thr * 5} of the "
                f"mirror plane: it would merge with its mirror. Move it to x>="
                f"{size.x / 2 + thr * 5 + 1e-3:.4f} or center it on x=0")
    mat = Matrix.LocRotScale(loc, None, size)
    with _bm(obj) as bm:
        n0 = len(bm.verts)
        before = set(bm.faces)
        if kind == "cube":
            ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
        else:
            seg = max(3, int(segments))
            ret = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2 + 2,
                                            radius=0.5, matrix=mat)
        new_verts = ret["verts"]
        if straddle:
            faces = list({f for v in new_verts for f in v.link_faces})
            bmesh.ops.bisect_plane(bm, geom=_geom_of_faces(faces), dist=EPS,
                                   plane_co=(0, 0, 0), plane_no=(1, 0, 0), clear_inner=True)
        _tag_new(obj, bm, before, part)
        _finish(bm)
        return {"faces": [f.index for f in bm.faces if f not in before],
                "verts": len(bm.verts) - n0}


# --------------------------------------------------------------------------- diagnostics
def seam_report(obj):
    """Counts of problems around the mirror plane. ok=True when all are zero."""
    with _bm(obj, write=False) as bm:
        neg = sum(1 for v in bm.verts if v.co.x < -EPS)
        cen = len(_center_faces(bm))
        gaps = sum(1 for v in bm.verts if EPS <= abs(v.co.x) < SEAM_TOL)
        opened = sum(1 for e in bm.edges
                     if len(e.link_faces) == 1 and any(abs(v.co.x) >= EPS for v in e.verts))
    return {"verts_negative_x": neg, "center_faces": cen, "near_center_gaps": gaps,
            "open_edges_off_center": opened,
            "ok": neg == 0 and cen == 0 and gaps == 0 and opened == 0}


def fix_seam(obj):
    """Pin |x|<0.002 verts to 0, merge the ones that collapse, drop x=0 faces. Returns seam_report."""
    with _bm(obj) as bm:
        moved = [v for v in bm.verts if abs(v.co.x) < SEAM_TOL]
        for v in moved:
            v.co.x = 0.0
        if moved:
            bmesh.ops.remove_doubles(bm, verts=moved, dist=EPS)
        _finish(bm)
    return seam_report(obj)


def _counts(me):
    me.calc_loop_triangles()
    return {"verts": len(me.vertices), "faces": len(me.polygons),
            "tris": len(me.loop_triangles)}


def _nonmanifold(me):
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        return sum(1 for e in bm.edges if not e.is_manifold)
    finally:
        bm.free()


def stats(obj):
    """Base and evaluated verts/faces/tris, non_quads (base) and nonmanifold_eval.

    nonmanifold_eval = edges of the EVALUATED mesh (after Mirror/Subsurf) that are boundary,
    wire or shared by >2 faces. Must be 0 for a closed model.
    flipped_faces = manifold edges whose faces have inconsistent winding (flipped normals) in the
    EVALUATED mesh (flipped_faces_base: same on the base mesh). Must be 0.
    """
    base = _counts(obj.data)
    dg = bpy.context.evaluated_depsgraph_get()
    eo = obj.evaluated_get(dg)
    me = eo.to_mesh()
    try:
        ev = _counts(me)
        nm = _nonmanifold(me)
        fl = _flipped_count(me)
    finally:
        eo.to_mesh_clear()
    non_quads = sum(1 for p in obj.data.polygons if len(p.vertices) != 4)
    return {"base": base, "evaluated": ev, "non_quads": non_quads, "nonmanifold_eval": nm,
            "flipped_faces": fl, "flipped_faces_base": _flipped_count(obj.data)}
