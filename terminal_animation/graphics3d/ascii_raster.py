"""Batched acceleration of the shared software renderer for dense ASCII sampling."""

from .ascii import np
from .lighting import _FILL_POSITION, _KEY, _RIM
from .math3d import IDENTITY, ORIGIN
from .raster import SoftwareRenderer


def _bounds(x0, y0, x1, y1, width, height):
    x0 = np.maximum(0, np.ceil(x0 - 0.5).astype(np.int32))
    y0 = np.maximum(0, np.ceil(y0 - 0.5).astype(np.int32))
    x1 = np.minimum(width-1, np.floor(x1 - 0.5).astype(np.int32))
    y1 = np.minimum(height-1, np.floor(y1 - 0.5).astype(np.int32))
    return x0, y0, x1, y1


def _grid(left, top, right, bottom):
    width = np.maximum(1, right - left + 1)
    count = np.maximum(0, right - left + 1) * np.maximum(0, bottom - top + 1)
    total = int(count.sum())
    if total == 0:
        empty = np.empty(0, dtype=np.int32)
        return empty, empty, empty
    owners = np.repeat(np.arange(len(count), dtype=np.int32), count)
    offset = np.arange(total, dtype=np.int32) - np.repeat(np.cumsum(count, dtype=np.int32) - count, count)
    return owners, left[owners] + offset % width[owners], top[owners] + offset // width[owners]


class AsciiRasterizer(SoftwareRenderer):
    def __init__(self, frame, camera):
        super().__init__(frame, camera)
        self._triangles = []
        self._mesh_batches = []
        self._mesh_cache = {}
        self._spheres = []

    def mesh(self, mesh, material, *, position=ORIGIN, rotation=IDENTITY, surface=0, face_surface=None):
        if np is None:
            return super().mesh(mesh, material, position=position, rotation=rotation,
                                surface=surface, face_surface=face_surface)
        cache_key = id(mesh), surface, face_surface
        cached = self._mesh_cache.get(cache_key)
        if cached is None:
            vertices = np.array([(v.x, v.y, v.z) for v in mesh.vertices], dtype=np.float32)
            faces = np.array([face.indices for face in mesh.faces], dtype=np.int32)
            normals = np.array([(f.normal.x, f.normal.y, f.normal.z) for f in mesh.faces], dtype=np.float32)
            labels = np.array([surface if face_surface is None else face_surface(f.normal)
                               for f in mesh.faces], dtype=np.uint8)
            cached = self._mesh_cache[cache_key] = mesh, vertices, faces, normals, labels
        _, vertices, faces, normals, labels = cached
        basis = np.array([(v.x, v.y, v.z) for v in (rotation.x, rotation.y, rotation.z)], dtype=np.float32)
        origin = np.array((position.x, position.y, position.z), dtype=np.float32)
        eye = self.camera.eye
        coords = vertices @ basis + origin
        normal = normals @ basis
        relative = coords - (eye.x, eye.y, eye.z)
        front = (normal * relative[faces[:, 0]]).sum(axis=1) < 0
        camera = self.camera
        def axis(direction):
            return (direction.x, direction.y, direction.z)
        depth = relative @ axis(camera.forward)
        front &= np.all(depth[faces] > 0.05, axis=1)
        if not front.any():
            return
        face = faces[front]
        focal = camera.focal / np.maximum(0.05, depth)
        projected = np.column_stack((camera.width / 2 + relative @ axis(camera.right) * focal * camera.pixel_aspect,
                                     camera.height / 2 - relative @ axis(camera.up) * focal, depth)).astype(np.float32)
        color = self._sphere_ink(camera, normal[front].T, coords[face[:,0]].T,
                                 *material.color, material.metal)
        quad = face[:,2] != face[:,3]
        self._mesh_batches.append((projected[face[:,:3]], color, labels[front]))
        self._mesh_batches.append((projected[face[quad][:,(0,2,3)]], color[quad], labels[front][quad]))

    def triangle(self, a, b, c, color, surface=0):
        if np is None:
            return super().triangle(a, b, c, color, surface)
        self._triangles.append((a, b, c, color, surface))

    def sphere(self, center, radius, material, *, surface=0):
        if np is None:
            return super().sphere(center, radius, material, surface=surface)
        projected = self.camera.project(center)
        if projected is None:
            return
        x, y, depth = projected
        h = max(0.68, self.camera.focal * radius / depth)
        w = h * self.camera.pixel_aspect
        self._spheres.append((x, y, depth, w, h, radius, center.x, center.y, center.z,
                              *material.color, material.metal, surface))

    def finish(self) -> None:
        if self._triangles or self._mesh_batches:
            self._flush_triangles()
            self._triangles.clear()
            self._mesh_batches.clear()
        if self._spheres:
            self._flush_spheres()
            self._spheres.clear()

    def _scatter(self, pixels, depth, colors, labels) -> None:
        frame = self.frame
        zbuffer = frame.depth.values
        depth = depth.astype(zbuffer.dtype, copy=False)
        visible = depth < zbuffer[pixels]
        i, z = pixels[visible], depth[visible]
        np.minimum.at(zbuffer, i, z)
        near = z == zbuffer[i]
        frame.pixels[i[near]] = colors[visible][near]
        frame.surfaces[i[near]] = labels[visible][near]

    def _flush_triangles(self):
        if self._triangles:
            first, second, third, colors, labels = zip(*self._triangles)
            self._mesh_batches.append((np.stack((first,second,third),axis=1).astype(np.float32),
                                       np.asarray(colors),np.asarray(labels)))
        vertices, colors, labels = (np.concatenate(field) for field in zip(*self._mesh_batches))
        a, b, c = vertices.transpose(1,2,0)
        ax, ay, az = a
        bx, by, bz = b
        cx, cy, cz = c
        area = (by-cy)*(ax-cx) + (cx-bx)*(ay-cy)
        left, top, right, bottom = _bounds(np.minimum(np.minimum(ax,bx),cx),
            np.minimum(np.minimum(ay,by),cy), np.maximum(np.maximum(ax,bx),cx),
            np.maximum(np.maximum(ay,by),cy), self.frame.width, self.frame.height)
        right = np.where(np.abs(area) < 1e-5, -1, right)
        t, x, y = _grid(left, top, right, bottom)
        px = x.astype(np.float32) + 0.5 - cx[t]
        py = y.astype(np.float32) + 0.5 - cy[t]
        wa = ((by-cy)[t] * px + (cx-bx)[t] * py) / area[t]
        wb = ((cy-ay)[t] * px + (ax-cx)[t] * py) / area[t]
        wc = 1 - wa - wb
        inside = (wa >= -1e-6) & (wb >= -1e-6) & (wc >= -1e-6)
        triangles = t[inside]
        reciprocal = wa[inside] / az[triangles] + wb[inside] / bz[triangles] + wc[inside] / cz[triangles]
        indices = y[inside] * self.frame.width + x[inside]
        self._scatter(indices, 1 / reciprocal, colors[triangles], labels[triangles])

    def _flush_spheres(self):
        sx, sy, depth, rx, ry, radius, cx, cy, cz, r, g, b, metal, tags = (
            np.asarray(self._spheres, dtype=np.float32).T
        )
        owner, x, y = _grid(*_bounds(sx-rx, sy-ry, sx+rx, sy+ry, self.frame.width, self.frame.height))
        u = (x + 0.5 - sx[owner]) / rx[owner]
        v = (sy[owner] - y - 0.5) / ry[owner]
        dist = u*u + v*v
        mask = dist < 1
        owner, u, v = owner[mask], u[mask], v[mask]
        w = np.sqrt(1 - dist[mask])
        index = y[mask] * self.frame.width + x[mask]
        z = depth[owner] - radius[owner] * w
        visible = z < self.frame.depth.values[index]
        owner, u, v, w, z, index = (v_[visible] for v_ in (owner,u,v,w,z,index))
        cam = self.camera
        normal = [getattr(cam.right, k)*u + getattr(cam.up,k)*v - getattr(cam.forward,k)*w
                  for k in ("x", "y", "z")]
        point = [coord[owner] + n * radius[owner] for coord, n in zip((cx,cy,cz), normal)]
        color = self._sphere_ink(cam, normal, point, r[owner], g[owner], b[owner], metal[owner])
        self._scatter(index, z, color, tags[owner])

    @staticmethod
    def _sphere_ink(camera, normal, point, r, g, b, metal):
        def coordinates(v):
            return v.x, v.y, v.z

        def dot(a, b):
            return sum(x*y for x, y in zip(a,b))

        def relative(reference):
            return [a-b for a,b in zip(coordinates(reference),point)]

        def unit(vector, length_sq):
            length = np.maximum(1e-12, np.sqrt(length_sq))
            return [v / length for v in vector]

        key = np.maximum(0, dot(normal, coordinates(_KEY)))
        rim = np.maximum(0, dot(normal, coordinates(_RIM)))
        local = relative(_FILL_POSITION)
        ds = dot(local,local)
        falloff = 0.40 * np.maximum(0, dot(normal, unit(local,ds))) / (1+ds*0.18)
        view = relative(camera.eye)
        view = unit(view,dot(view,view))
        half = [a+b for a,b in zip(view,coordinates(_KEY))]
        specular = np.maximum(0,dot(normal,unit(half,dot(half,half)))) ** 15
        reflection_y = normal[1] * (2*np.maximum(0,dot(normal,view))) - view[1]
        stripe = np.maximum(0,1-np.abs(reflection_y-0.37)*3.1) ** 5
        highlight = metal * (0.48*specular + 0.33*stripe)
        diffuse = 0.21 + 0.13*np.maximum(0,normal[1]) + 0.67*key + 0.17*rim + 0.12*metal
        values = (r*(diffuse+falloff)+255*highlight,
                  g*(diffuse+falloff*0.67)+209*highlight,
                  b*(diffuse+falloff*0.38+rim*0.20)+116*highlight)
        r,g,b = (np.clip(c,0,255).astype(np.int32) for c in values)
        return (r << 16) | (g << 8) | b
