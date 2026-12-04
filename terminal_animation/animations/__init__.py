"""Built-in animations available from the CLI."""

from functools import partial

from .christmas import ChristmasScene
from .christmas_m4 import ChristmasSceneM4
from .christmas_m8 import ChristmasSceneM8
from .christmas_v2 import ChristmasSceneV2
from .christmas_v3 import ChristmasSceneV3
from .christmas_v4 import ChristmasSceneV4
from .cube import Cube
from .m3_demo import TimelineDemo
from .donut import Donut
from .fire import Fire
from .matrix import MatrixRain
from .rose_bouquet import RoseBouquet
from .rose_m8 import RoseBouquetM8
from .starfield import Starfield
from .torus3d import Torus3D

NUMPY_ANIMATIONS = frozenset(('torus-3d', 'm3-growth', 'm3-bloom', 'christmas-m4', 'christmas-m8', 'rose-bouquet', 'rose-bouquet-m8'))


ANIMATIONS = {
    "matrix": MatrixRain,
    "cube": Cube,
    "donut": Donut,
    "torus-3d": Torus3D,
    "m3-growth": partial(TimelineDemo, "growth"),
    "m3-bloom": partial(TimelineDemo, "bloom"),
    "fire": Fire,
    "starfield": Starfield,
    "christmas": ChristmasScene,
    "christmas-v2": ChristmasSceneV2,
    "christmas-v3": ChristmasSceneV3,
    "christmas-v4": ChristmasSceneV4,
    "christmas-m4": ChristmasSceneM4,
    "christmas-m8": ChristmasSceneM8,
    "rose-bouquet": RoseBouquet,
    "rose-bouquet-m8": RoseBouquetM8,
}
