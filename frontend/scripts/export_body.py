"""Export the realistic bodies of Blender's Human Base Meshes bundle for the 3D body view.

The bundle (CC0, https://www.blender.org/download/demo-files/) must be the open file:

    blender -b human_base_meshes_bundle.blend --python frontend/scripts/export_body.py

Each figure is written to src/features/body/assets as a GLB, in the app's model space:
metres, y up, feet at y = 0, facing +z. The mesh is decimated to keep it light; its
normals are taken from the high resolution surface, so it still shades smoothly. Every
vertex carries the anatomical zone it belongs to (attribute _ZONE, an index into the
"zones" list stored with the mesh), read from the bundle's sculpt face sets. The .blend
file is not modified.
"""

# system imports
import os
import sys
from pathlib import Path

# third-party imports
import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))

# local imports
import body_regions  # noqa: E402
import body_zones  # noqa: E402

# Heights must match figureHeight() in src/features/body/three/model.ts.
HEIGHTS = {"female": 1.66, "male": 1.76}
# Share of the level 1 triangles kept (about 85k before).
BODY_RATIO = 0.45
EYE_RATIO = 0.2
OUTPUT = Path(__file__).resolve().parents[1] / "src/features/body/assets"

# Joint centres for the left side, in (x, up, front); the right side is mirrored.
JOINTS = {
    "female": {
        "shoulder": (0.175, 1.31, -0.01),
        "elbow": (0.235, 1.09, -0.028),
        "wrist": (0.325, 0.89, 0.022),
        "hip": (0.13, 0.88, 0.01),
        "knee": (0.107, 0.48, -0.002),
        "ankle": (0.125, 0.09, -0.042),
    },
    "male": {
        "shoulder": (0.205, 1.4, -0.01),
        "elbow": (0.305, 1.14, 0.0),
        "wrist": (0.39, 0.93, 0.06),
        "hip": (0.14, 0.92, 0.01),
        "knee": (0.138, 0.5, -0.005),
        "ankle": (0.175, 0.09, -0.06),
    },
}
ZONES = body_zones.IDS
PAIRED = {z[5:] for z in ZONES if z.startswith("left_") and "right_" + z[5:] in ZONES}


def evaluated(source: bpy.types.Object, level: int) -> bpy.types.Mesh:
    """A copy of the object's mesh with its modifiers applied, at this multires level."""
    multires = next((m for m in source.modifiers if m.type == "MULTIRES"), None)
    previous = multires.levels if multires else 0
    if multires:
        multires.levels = level
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(source.evaluated_get(depsgraph), depsgraph=depsgraph)
    if multires:
        multires.levels = previous
    return mesh


def decimated(mesh: bpy.types.Mesh, ratio: float) -> bpy.types.Mesh:
    """The mesh with fewer triangles, the same on both sides."""
    holder = bpy.data.objects.new("decimate", mesh)
    bpy.context.scene.collection.objects.link(holder)
    modifier = holder.modifiers.new("decimate", "DECIMATE")
    modifier.ratio = ratio
    modifier.use_symmetry = True
    modifier.symmetry_axis = "X"
    modifier.use_collapse_triangulate = True
    result = evaluated(holder, 0)
    bpy.data.objects.remove(holder)
    return result


class Body:
    """Zones of one figure, told from its high resolution surface."""

    def __init__(self, figure: str, mesh: bpy.types.Mesh, scale: float, feet: float):
        self.mesh = mesh
        self.scale = scale
        self.feet = feet
        self.sets = [d.value for d in mesh.attributes[".sculpt_face_set"].data]
        self.tree = BVHTree.FromPolygons(
            [v.co for v in mesh.vertices], [p.vertices for p in mesh.polygons]
        )
        centres: dict[int, list[Vector]] = {}
        for polygon, face_set in zip(mesh.polygons, self.sets):
            centres.setdefault(face_set, []).append(self.place(polygon.center))
        joints = {name: Vector(position) for name, position in JOINTS[figure].items()}
        self.regions = body_regions.Regions(centres, joints)

    def place(self, co: Vector) -> Vector:
        """Blender coordinates to model space: (x, up, front)."""
        return Vector((co.x * self.scale, (co.z - self.feet) * self.scale, -co.y * self.scale))

    def zone(self, co: Vector) -> str:
        """Anatomical zone of the surface closest to a point, in Blender coordinates."""
        _, normal, index, _ = self.tree.find_nearest(co)
        face = Vector((normal.x, normal.z, -normal.y))
        return self.regions.zone(self.place(co), face, self.sets[index], PAIRED)


def figure_mesh(figure: str, height: float) -> bpy.types.Mesh:
    """The light body and its eyes as one mesh in model space, with normals and zones."""
    source = bpy.data.objects[f"GEO-body_{figure}_realistic"]
    fine = evaluated(source, 2)
    feet = min(v.co.z for v in fine.vertices)
    scale = height / (max(v.co.z for v in fine.vertices) - feet)
    body = Body(figure, fine, scale, feet)
    fine_normals = [v.normal.copy() for v in fine.vertices]

    light = decimated(evaluated(source, 1), BODY_RATIO)
    zones: list[int] = []
    normals: list[Vector] = []
    for vertex in light.vertices:
        zones.append(ZONES.index(body.zone(vertex.co)))
        _, normal, index, _ = body.tree.find_nearest(vertex.co)
        # Blend the fine vertex normals of that face, the nearer the heavier.
        corners = fine.polygons[index].vertices
        weights = [1 / ((fine.vertices[i].co - vertex.co).length + 1e-6) for i in corners]
        normals.append(sum((fine_normals[i] * w for i, w in zip(corners, weights)), Vector()))

    merged = bmesh.new()
    merged.from_mesh(light)
    bmesh.ops.triangulate(merged, faces=merged.faces[:])
    for eye in (child for child in source.children if child.type == "MESH"):
        part = decimated(evaluated(eye, 0), EYE_RATIO)
        part.transform(source.matrix_world.inverted() @ eye.matrix_world)
        side = "left" if sum(v.co.x for v in part.vertices) > 0 else "right"
        zones += [ZONES.index(f"{side}_eye")] * len(part.vertices)
        normals += [v.normal.copy() for v in part.vertices]
        merged.from_mesh(part)
        bpy.data.meshes.remove(part)

    mesh = bpy.data.meshes.new(f"{figure}_body")
    merged.to_mesh(mesh)
    merged.free()
    attribute = mesh.attributes.new("_ZONE", "FLOAT", "POINT")
    attribute.data.foreach_set("value", [float(z) for z in zones])
    for vertex in mesh.vertices:
        co = vertex.co
        vertex.co = (co.x * scale, co.y * scale, (co.z - feet) * scale)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    mesh.normals_split_custom_set_from_vertices([n.normalized() for n in normals])
    bpy.data.meshes.remove(fine)
    bpy.data.meshes.remove(light)
    return mesh


def export(figure: str, height: float) -> None:
    """Write one figure, from a temporary scene that holds nothing else."""
    mesh = figure_mesh(figure, height)
    window = bpy.context.window
    opened = window.scene
    scene = bpy.data.scenes.new("export")
    copy = bpy.data.objects.new(f"export_{figure}", mesh)
    copy["zones"] = ZONES
    scene.collection.objects.link(copy)
    window.scene = scene
    try:
        bpy.ops.export_scene.gltf(
            filepath=str(OUTPUT / f"{figure}.glb"),
            export_format="GLB",
            use_active_scene=True,
            export_yup=True,
            export_normals=True,
            export_texcoords=False,
            export_materials="NONE",
            export_attributes=True,
            export_extras=True,
        )
    finally:
        window.scene = opened
        bpy.data.objects.remove(copy)
        bpy.data.meshes.remove(mesh)
        bpy.data.scenes.remove(scene)
    print(f"{figure}: {(OUTPUT / f'{figure}.glb').stat().st_size} bytes")


if not os.environ.get("BODY_NO_EXPORT"):
    for name, size in HEIGHTS.items():
        export(name, size)
