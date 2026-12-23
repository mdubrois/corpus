"""Rules that cut the bundle's bodies into the zones of body_zones.py.

Everything is in model space, as a Vector (x, up, front): metres, the figure faces +front
and its left is +x. A rule gets a point of the surface, the surface normal there and the
sculpt face set of the bundle (see export_body.py), and answers with a zone id.

Rules are written for the left side; a point on the right side is mirrored first, so that
"lateral" is always +x. Paired zones come back without their side (it is added at the end).
Distances scale with the figure (`k`, 1 for a 1.7 m body): the landmarks are measured on
each mesh, the offsets are standard proportions of the human body.
"""

# system imports
import math

# third-party imports
from mathutils import Vector

# Face sets of the bundle's bodies (the same numbers on both figures).
UPPER_TORSO, WAIST, PELVIS, HEAD_AND_NECK, JAW = 1, 19, 18, 17, 22
MOUTH_SETS = (7, 8)
EYE_SETS = {2: "left", 3: "right"}
EAR_SETS = {4: "left", 5: "right"}
HAND_SETS = {9: "left", 10: "right"}
FOREARM_SETS = {12: "left", 11: "right"}
UPPER_ARM_SETS = {21: "left", 20: "right"}
THIGH_SETS = {24: "left", 23: "right"}
LOWER_LEG_SETS = {15: "left", 16: "right"}
FOOT_SETS = {14: "left", 13: "right", 25: "left", 26: "right", 31: "right"}
THUMB_ROOTS = {80: "left", 84: "right"}

FINGER_SETS: dict[int, tuple[str, str, str]] = {}  # face set -> side, finger, phalanx
for _side, _start, _order in (
    ("left", 64, ("little", "ring", "middle", "index")),
    ("right", 88, ("index", "middle", "ring", "little")),
):
    for _n, _finger in enumerate(_order):
        _first = _start + 4 * _n
        FINGER_SETS[_first] = (_side, _finger, "proximal")
        FINGER_SETS[_first + 1] = (_side, _finger, "middle")
        FINGER_SETS[_first + 2] = FINGER_SETS[_first + 3] = (_side, _finger, "distal")
for _side, _first in (("left", 81), ("right", 85)):
    FINGER_SETS[_first] = (_side, "thumb", "proximal")
    FINGER_SETS[_first + 1] = FINGER_SETS[_first + 2] = (_side, "thumb", "distal")

TOE_NAMES = ("second_toe", "third_toe", "fourth_toe", "little_toe")
TOE_SETS: dict[int, tuple[str, str]] = {36: ("right", "big_toe"), 37: ("right", "big_toe")}
TOE_SETS.update({46: ("left", "big_toe"), 47: ("left", "big_toe")})
for _n, _toe in enumerate(TOE_NAMES):
    for _set in (27 + _n, 32 + _n, 38 + _n, 42 + _n):
        TOE_SETS[_set] = ("right", _toe)
    for _set in range(48 + 4 * _n, 52 + 4 * _n):
        TOE_SETS[_set] = ("left", _toe)

UP = Vector((0, 1, 0))
FRONT = Vector((0, 0, 1))
OUT = Vector((1, 0, 0))


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


class Limb:
    """A limb segment from a to b: where along it a point is, and the angle round it."""

    def __init__(self, a: Vector, b: Vector):
        self.a = a
        self.axis = (b - a).normalized()
        self.length = (b - a).length
        self.front = (FRONT - self.axis * FRONT.dot(self.axis)).normalized()
        self.out = (OUT - self.axis * OUT.dot(self.axis)).normalized()

    def along(self, p: Vector) -> float:
        """0 at a, 1 at b."""
        return (p - self.a).dot(self.axis) / self.length

    def angle(self, p: Vector, zero: Vector | None = None, quarter: Vector | None = None) -> float:
        """Degrees round the axis: 0 to the front, +90 outward (away from the body), 180
        behind. `zero` and `quarter` choose other reference directions."""
        r = p - self.a
        r -= self.axis * r.dot(self.axis)
        zero = zero if zero is not None else self.front
        quarter = quarter if quarter is not None else self.out
        return math.degrees(math.atan2(r.dot(quarter), r.dot(zero)))


def flat(a: Vector, b: Vector) -> float:
    """Distance in the (x, up) plane, the view from the front."""
    return math.hypot(a.x - b.x, a.y - b.y)


class Regions:
    """The zones of one figure. `sets` maps each face set to the centres of its faces."""

    def __init__(self, sets: dict[int, list[Vector]], joints: dict[str, Vector]):
        self.sets = sets
        self.joints = joints
        self.height = max(p.y for pts in sets.values() for p in pts)
        self.k = self.height / 1.7
        self.measure()

    # ------------------------------------------------------------ landmarks
    def mean(self, key: int) -> Vector:
        pts = self.sets[key]
        return sum(pts, Vector()) / len(pts)

    def measure(self) -> None:
        k, sets, joints = self.k, self.sets, self.joints
        head = sets[HEAD_AND_NECK]
        self.eye = self.mean(2)
        self.ear = self.mean(4)
        self.top = max(p.y for p in head)
        self.skull_back = min(p.z for p in head)
        self.nose = max(
            (p for p in head if abs(p.x) < 0.02 and self.eye.y - 0.07 * k < p.y < self.eye.y),
            key=lambda p: p.z,
        )
        self.mouth = self.mean(8)
        self.chin = min((p for p in sets[JAW] if abs(p.x) < 0.02), key=lambda p: p.y)
        # Where the neck meets the chest at the front.
        self.notch = min((p for p in head if abs(p.x) < 0.02 and p.z > 0), key=lambda p: p.y)
        neck_points = [q for q in head if q.y < self.chin.y and q.y > self.notch.y]
        self.neck_z = (self.notch.z + min(q.z for q in neck_points)) / 2
        # How low the neck set goes at each distance from the middle (it rises to the sides).
        self.neck_floor: dict[int, float] = {}
        for q in head:
            if q.z > -0.02 and q.y < self.chin.y:
                b = int(abs(q.x) / (0.006 * k))
                self.neck_floor[b] = min(self.neck_floor.get(b, 9.0), q.y)
        torso = sets[UPPER_TORSO]
        chest = [p for p in torso if 0.03 < p.x < 0.16 * k and p.z > 0]
        self.nipple = max(chest, key=lambda p: p.z)
        self.costal = min(p.y for p in torso if abs(p.x) < 0.03 and p.z > 0.05)
        # The abdomen starts a little higher, where the sternum ends.
        self.abdomen_top = self.costal + 0.04 * k
        self.crotch = min(
            (p for p in sets[PELVIS] if abs(p.x) < 0.02 and p.z > 0), key=lambda p: p.y
        )
        self.pubis = self.crotch.y + 0.07 * k
        self.crest = self.crotch.y + 0.20 * k
        self.sacrum_end = self.crotch.y + 0.11 * k
        self.fold = self.crotch.y + 0.025 * k
        self.shoulder = joints["shoulder"]
        self.elbow = joints["elbow"]
        self.wrist = joints["wrist"]
        self.hip = joints["hip"]
        self.knee = joints["knee"]
        self.ankle = joints["ankle"]
        self.axilla = Vector((self.shoulder.x - 0.06 * k, self.shoulder.y - 0.07 * k, 0.0))
        self.arm = Limb(self.shoulder, self.elbow)
        self.forearm = Limb(self.elbow, self.wrist)
        self.thigh = Limb(self.hip, self.knee)
        self.shin = Limb(self.knee, self.ankle)
        feet = [p for key in (14, 25) for p in sets[key]]
        self.foot_x = sum(p.x for p in feet) / len(feet)
        self.foot_width = max(p.x for p in feet) - min(p.x for p in feet)
        self.heel_back = min(p.z for p in feet)
        # The front of the foot proper: toes are separate face sets.
        self.foot_front = max(p.z for p in feet)
        hand = sets[9]
        self.hand_bottom = min(p.y for p in hand)
        self.hand_mid_z = sum(p.z for p in hand) / len(hand)

    # ------------------------------------------------------------ entry
    def zone(self, point: Vector, normal: Vector, face_set: int, paired: set[str]) -> str:
        """The zone id of a surface point. `paired` holds the ids that exist on both sides."""
        left = point.x >= 0
        p = Vector((abs(point.x), point.y, point.z))
        n = Vector((normal.x if left else -normal.x, normal.y, normal.z))
        base = self.base(p, n, face_set, "left" if left else "right")
        if base in paired:
            return f"{'left' if left else 'right'}_{base}"
        return base

    def base(self, p: Vector, n: Vector, face_set: int, side: str) -> str:
        """Zone id of a left-side point, without the side for paired zones."""
        if face_set in FINGER_SETS:
            return self.finger(n, face_set)
        if face_set in TOE_SETS:
            return self.toe(n, face_set)
        if face_set in EYE_SETS:
            return "eye"
        if face_set in EAR_SETS:
            return "ear"
        if face_set in (HEAD_AND_NECK, JAW, *MOUTH_SETS):
            return self.head_or_neck(p, n, face_set)
        if face_set in (UPPER_TORSO, WAIST, PELVIS):
            return self.trunk(p, n, face_set)
        if face_set in UPPER_ARM_SETS:
            return self.upper_arm(p, n)
        if face_set in FOREARM_SETS:
            return self.forearm_zone(p, n)
        if face_set in HAND_SETS or face_set in THUMB_ROOTS:
            return self.hand(p, n, face_set)
        if face_set in THIGH_SETS:
            return self.thigh_zone(p, n)
        if face_set in LOWER_LEG_SETS:
            return self.leg(p, n)
        if face_set in FOOT_SETS:
            return self.foot(p, n)
        raise ValueError(f"Unknown face set {face_set}")

    # ------------------------------------------------------------ fingers and toes
    def finger(self, n: Vector, face_set: int) -> str:
        _, finger, phalanx = FINGER_SETS[face_set]
        # The palm faces the body (-x); the pad of the thumb faces backwards.
        palmar = (-n.x - n.z) > 0 if finger == "thumb" else n.x < 0.05
        return f"{finger}_{phalanx}_{'palmar' if palmar else 'dorsal'}"

    def toe(self, n: Vector, face_set: int) -> str:
        _, toe = TOE_SETS[face_set]
        return f"{toe}_{'plantar' if n.y < -0.3 else 'dorsal'}"

    # ------------------------------------------------------------ head and neck
    def head_or_neck(self, p: Vector, n: Vector, face_set: int) -> str:
        cut = self.neck_cut(p)
        if face_set == HEAD_AND_NECK and p.y < cut:
            return self.neck(p, n)
        # The face is in front of the ears; the skull is the rest.
        if face_set != HEAD_AND_NECK or p.z > self.ear.z + 0.03 * self.k:
            return self.face(p, n, face_set)
        return self.skull(p, n)

    def neck_cut(self, p: Vector) -> float:
        """Height under which the head set is neck: under the chin at the front, higher
        under the skull behind."""
        k = self.k
        front = self.chin.y - 0.005 * k
        behind = self.ear.y - 0.035 * k
        return front + clamp((self.chin.z - p.z) / (0.14 * k)) * (behind - front)

    def skull(self, p: Vector, n: Vector) -> str:
        k, eye, ear = self.k, self.eye, self.ear
        mastoid = Vector((ear.x - 0.006 * k, ear.y - 0.03 * k, ear.z - 0.035 * k))
        if (p - mastoid).length < 0.03 * k and p.z < ear.z:
            return "mastoid"
        if (
            p.x > 0.055 * k
            and eye.y - 0.02 * k < p.y < eye.y + 0.075 * k
            and p.z > ear.z + 0.012 * k
        ):
            return "temporal"
        if p.z < ear.z - 0.025 * k and p.y < ear.y + 0.05 * k:
            return "occipital"
        if p.z > ear.z + 0.015 * k and p.y > eye.y + 0.03 * k:
            return "frontal"
        return "parietal"

    def face(self, p: Vector, n: Vector, face_set: int) -> str:
        k, eye, ear, mouth, nose = self.k, self.eye, self.ear, self.mouth, self.nose
        # ---- forehead, temple and crown
        if p.y > eye.y + 0.03 * k:
            return self.skull(p, n)
        if p.x > 0.055 * k and p.y > eye.y - 0.02 * k and p.z < eye.z:
            return "temporal"
        # ---- the nose, along the middle (first: its sides reach the eyelids)
        near_nose = self.nose_zone(p, n)
        if near_nose:
            return near_nose
        # ---- around the eye
        if flat(p, Vector((eye.x, eye.y, 0))) < 0.017 * k:
            return "eye"
        if abs(p.x - eye.x) < 0.028 * k and p.z > eye.z - 0.03 * k:
            if eye.y + 0.012 * k < p.y <= eye.y + 0.03 * k:
                return "suprapalpebral"
            if eye.y - 0.03 * k < p.y < eye.y - 0.012 * k:
                return "infrapalpebral"
        # ---- lips and chin
        lips = self.lips(p, n)
        if lips:
            return lips
        if abs(p.x) < 0.03 * k and p.y < mouth.y - 0.021 * k and (
            face_set == JAW or p.y < mouth.y - 0.03 * k
        ):
            return "mentolabial" if p.y > mouth.y - 0.03 * k else "mental"
        # ---- nasolabial groove: from the wing of the nose to the corner of the mouth
        wing = Vector((0.024 * k, nose.y - 0.008 * k, 0))
        corner = Vector((0.03 * k, mouth.y + 0.004 * k, 0))
        if p.z > nose.z - 0.06 * k and self.near_segment(p, wing, corner) < 0.007 * k:
            return "nasolabial"
        if face_set == JAW:
            # The back of the jaw, in front of the ear, is the masseter and the parotid.
            if p.x > 0.05 * k and p.z < ear.z + 0.09 * k and p.y > self.chin.y + 0.03 * k:
                return "parotid"
            return "jaw"
        # ---- cheek
        cheekbone = Vector((0.055 * k, eye.y - 0.035 * k, 0))
        if flat(p, cheekbone) < 0.022 * k and p.x > 0.03 * k:
            return "zygomatic"
        if p.y > eye.y - 0.055 * k and p.x < 0.05 * k:
            return "infraorbital"
        if p.x > 0.072 * k and p.z < ear.z + 0.085 * k:
            return "parotid"
        return "buccal"

    @staticmethod
    def near_segment(p: Vector, a: Vector, b: Vector) -> float:
        ab = Vector((b.x - a.x, b.y - a.y, 0))
        ap = Vector((p.x - a.x, p.y - a.y, 0))
        t = clamp(ap.dot(ab) / ab.length_squared)
        return (ap - ab * t).length

    def nose_zone(self, p: Vector, n: Vector) -> str | None:
        k, eye, nose = self.k, self.eye, self.nose
        if abs(p.x) > 0.028 * k or p.y > eye.y + 0.02 * k or p.y < nose.y - 0.025 * k:
            return None
        if p.z < nose.z - 0.045 * k:
            return None  # the cheek behind
        tip = (p - nose).length
        if tip < 0.013 * k:
            return "nose_tip"
        under = n.y < -0.35 and p.y < nose.y + 0.005 * k
        if under:
            if p.x < 0.005 * k:
                return "columella"
            if p.x < 0.017 * k:
                return "nostril"
        if p.y < nose.y + 0.012 * k and p.x > 0.009 * k:
            return "nose_wing"
        bridge = eye.y - 0.012 * k
        if p.y > bridge and p.x < 0.018 * k:
            return "nose_root"
        if p.x < 0.011 * k:
            return "nose_dorsum"
        if p.x < 0.026 * k and p.y > nose.y - 0.005 * k:
            return "nose_side"
        return None

    def lips(self, p: Vector, n: Vector) -> str | None:
        k, mouth, nose = self.k, self.mouth, self.nose
        if abs(p.x) > 0.036 * k or p.z < nose.z - 0.085 * k:
            return None
        if abs(p.y - mouth.y) < 0.003 * k:
            return "mouth"
        if mouth.y < p.y < mouth.y + 0.021 * k:
            return "upper_lip"
        if mouth.y - 0.021 * k < p.y < mouth.y:
            return "lower_lip"
        return None

    def neck(self, p: Vector, n: Vector) -> str:
        """Regions of the neck, told by the angle round it (0 in front, 180 behind) and
        the height: the sternocleidomastoid runs from the notch (35 degrees) up to the
        mastoid (80 degrees) and splits the front triangles from the back ones."""
        k = self.k
        base = self.notch.y
        t = (p.y - base) / (self.chin.y - base)
        phi = math.degrees(math.atan2(p.x, p.z - self.neck_z))
        muscle = 35 + 45 * clamp(t)
        floor = self.neck_floor.get(int(p.x / (0.006 * k)), base)
        height = p.y - floor
        if phi < muscle - 11:
            if height < 0.015 * k and 12 < phi < muscle + 8:
                return "lesser_supraclavicular_fossa"
            if t > 0.8:
                return "submental_triangle" if p.x < 0.03 * k else "submandibular_triangle"
            if p.x < 0.012 * k:
                return "anterior_neck"
            return "carotid_triangle" if t > 0.55 else "muscular_triangle"
        if phi < muscle + 11:
            return "sternocleidomastoid"
        if height < 0.018 * k:
            return "greater_supraclavicular_fossa"
        if height < 0.04 * k:
            return "omoclavicular_triangle"
        return "lateral_neck" if phi < 150 else "nape"

    # ------------------------------------------------------------ trunk
    def trunk(self, p: Vector, n: Vector, face_set: int) -> str:
        k = self.k
        sh = self.shoulder
        front = n.z > 0.35 or (p.z > 0 and n.z > -0.1)
        behind = n.z < -0.35 or (not front and p.z < 0)
        # The deltoid caps the shoulder; in front, the groove with the chest ends it.
        if front:
            across = p.x - (sh.x - 0.035 * k)
            if across > 0 and sh.y - 0.09 * k < p.y < sh.y + 0.04 * k:
                return "shoulder"
            if -0.035 * k < across <= 0 and sh.y - 0.07 * k < p.y < sh.y + 0.0:
                return "clavipectoral_triangle"
        elif flat(p, sh) < 0.075 * k and n.x > -0.3:
            return "shoulder"
        if p.y > self.crotch.y + 0.3 * k and flat(p, self.axilla) < 0.034 * k:
            return "axillary_fossa"
        if p.y > self.crotch.y + 0.3 * k and flat(p, self.axilla) < 0.075 * k and (
            n.x > -0.2 or p.x > self.axilla.x
        ):
            return "axillary_region"
        if behind:
            return self.back(p, n)
        if p.y >= self.abdomen_top:
            return self.chest(p, n)
        if self.perineum(p, n):
            return self.perineum(p, n)
        return self.abdomen(p, n, front)

    def perineum(self, p: Vector, n: Vector) -> str | None:
        """The underside between the legs, from the pubis to the coccyx."""
        k = self.k
        if p.y > self.crotch.y + 0.035 * k or abs(p.x) > 0.06 * k or n.y > -0.25:
            return None
        front, back = self.crotch.z + 0.03 * k, -0.085 * k
        along = (p.z - back) / (front - back)
        if along > 0.68:
            return "urogenital_triangle"
        if along < 0.32:
            return "anal_triangle"
        return "perineal_region"

    def chest(self, p: Vector, n: Vector) -> str:
        k, nip, notch = self.k, self.nipple, self.notch
        if p.x < 0.018 * k and n.z > 0.2 and p.y > self.abdomen_top:
            return "sternum"
        if (p - nip).length < 0.05 * k:
            return "mammary"
        clavicle_end = Vector((self.shoulder.x - 0.03 * k, self.shoulder.y + 0.01 * k, 0))
        clavicle_start = Vector((0.02 * k, notch.y + 0.01 * k, 0))
        below = p.y - (
            clavicle_start.y
            + clamp((p.x - clavicle_start.x) / (clavicle_end.x - clavicle_start.x))
            * (clavicle_end.y - clavicle_start.y)
        )
        if -0.04 * k < below < 0.0 and 0.03 * k < p.x < clavicle_end.x - 0.03 * k:
            return "infraclavicular_fossa"
        if nip.y - 0.09 * k < p.y < nip.y - 0.045 * k and abs(p.x - nip.x) < 0.07 * k:
            return "inframammary"
        if p.x > nip.x + 0.04 * k or n.z < 0.45:
            return "lateral_pectoral"
        return "chest"

    def abdomen(self, p: Vector, n: Vector, front: bool) -> str:
        k = self.k
        top, bottom = self.abdomen_top, self.pubis
        third = (top - bottom) / 3
        row = 0 if p.y >= top - third else 1 if p.y >= top - 2 * third else 2
        lateral = p.x > 0.085 * k
        if row == 2 and not front and n.z < 0.45:
            return "hip"
        if row == 0:
            return "hypochondrium" if lateral else "epigastric"
        if row == 1:
            return "flank" if lateral else "umbilical"
        return "inguinal" if lateral else "pubic"

    def back(self, p: Vector, n: Vector) -> str:
        k = self.k
        notch = self.notch.y
        s1 = notch - 0.2 * k
        s2 = notch - 0.33 * k
        under = self.perineum(p, n)
        if under:
            return under
        # Below the crest: the buttock, its fold, the cleft and the sacrum.
        if p.y < self.fold - 0.016 * k:
            return "posterior_thigh"
        if p.y < self.crest:
            if flat(p, Vector((0, self.sacrum_end - 0.01 * k, 0))) < 0.026 * k:
                return "coccygeal_foveola"
            if p.x < 0.016 * k and p.y < self.sacrum_end:
                return "intergluteal_cleft"
            if p.x < 0.055 * k and p.y > self.sacrum_end:
                return "sacral"
            if p.y < self.fold + 0.016 * k:
                return "gluteal_fold"
            return "buttock"
        if p.x < 0.012 * k:
            return "vertebral"
        if flat(p, Vector((0.095 * k, self.crest + 0.015 * k, 0))) < 0.026 * k:
            return "inferior_lumbar_triangle"
        if flat(p, Vector((0.1 * k, s2 - 0.01 * k, 0))) < 0.026 * k:
            return "superior_lumbar_triangle"
        if flat(p, Vector((0.07 * k, s1 - 0.014 * k, 0))) < 0.034 * k:
            return "auscultation_triangle"
        if p.y >= s1:
            return "scapular"
        if p.y >= s2:
            return "infrascapular"
        return "lumbar"

    # ------------------------------------------------------------ arm
    def upper_arm(self, p: Vector, n: Vector) -> str:
        k = self.k
        if flat(p, self.axilla) < 0.034 * k:
            return "axillary_fossa"
        if flat(p, self.axilla) < 0.075 * k and n.x < 0.1:
            return "axillary_region"
        elbow = self.elbow_zone(p)
        if elbow:
            return elbow
        t = self.arm.along(p)
        angle = self.arm.angle(p)
        medial = -140 < angle < -45
        if t < 0.38 and not medial:
            return "shoulder"
        if -50 <= angle < 50:
            return "anterior_arm"
        if 50 <= angle < 115:
            return "lateral_bicipital_groove"
        if -115 <= angle < -50:
            return "medial_bicipital_groove"
        return "posterior_arm"

    def elbow_zone(self, p: Vector) -> str | None:
        """The elbow: a sphere round the joint, cut by the side it faces."""
        k = self.k
        if (p - self.elbow).length > 0.062 * k:
            return None
        angle = self.arm.angle(p)
        fossa = self.elbow + self.arm.front * 0.03 * k
        if abs(angle) < 60 and (p - fossa).length < 0.03 * k:
            return "cubital_fossa"
        if abs(angle) < 65:
            return "anterior_elbow"
        if abs(angle) > 115:
            return "posterior_elbow"
        return "elbow"

    def forearm_zone(self, p: Vector, n: Vector) -> str:
        k = self.k
        elbow = self.elbow_zone(p)
        if elbow:
            return elbow
        f = self.forearm
        # In this pose the palm faces the body: the front of the forearm looks inwards.
        angle = f.angle(p, zero=-f.out, quarter=f.front)
        if (p - self.wrist).length < 0.04 * k:
            if abs(angle) < 60:
                return "anterior_wrist"
            if abs(angle) > 120:
                return "posterior_wrist"
            return "wrist"
        if abs(angle) < 50:
            return "anterior_forearm"
        if 50 <= angle < 130:
            return "radial_border"
        if -130 <= angle < -50:
            return "ulnar_border"
        return "posterior_forearm"

    def hand(self, p: Vector, n: Vector, face_set: int) -> str:
        k = self.k
        reach = max(self.wrist.y - self.hand_bottom, 1e-6)
        u = (self.wrist.y - p.y) / reach
        if u < 0.08 and (p - self.wrist).length < 0.04 * k:
            angle = self.forearm.angle(p, zero=-self.forearm.out, quarter=self.forearm.front)
            return "anterior_wrist" if abs(angle) < 60 else "posterior_wrist" if abs(angle) > 120 else "wrist"
        palmar = n.x < -0.3
        dorsal = n.x > 0.3
        if face_set in THUMB_ROOTS and not dorsal:
            return "thenar_eminence"
        if u > 0.74:
            return "metacarpal"
        if palmar:
            if u < 0.62 and p.z > self.hand_mid_z + 0.012 * k:
                return "thenar_eminence"
            if u < 0.62 and p.z < self.hand_mid_z - 0.012 * k:
                return "hypothenar_eminence"
            return "palm"
        if dorsal:
            return "hand_dorsum"
        return "hand"

    # ------------------------------------------------------------ leg
    def thigh_zone(self, p: Vector, n: Vector) -> str:
        k = self.k
        knee = self.knee_zone(p)
        if knee:
            return knee
        angle = self.thigh.angle(p)
        trochanter = Vector((self.hip.x + 0.04 * k, self.hip.y, 0))
        if flat(p, trochanter) < 0.07 * k and abs(n.z) < 0.6 and angle > 40:
            return "hip"
        if abs(angle) > 110 and p.x > 0.012 * k and p.y > self.fold - 0.016 * k:
            return "gluteal_fold" if p.y < self.fold + 0.016 * k else "buttock"
        femoral = Vector((self.hip.x - 0.045 * k, self.crotch.y + 0.05 * k, 0))
        if n.z > 0.2 and flat(p, femoral) < 0.04 * k:
            return "femoral_triangle"
        if abs(angle) < 65:
            return "anterior_thigh"
        if abs(angle) > 115:
            return "posterior_thigh"
        return "thigh"

    def knee_zone(self, p: Vector) -> str | None:
        k = self.k
        if (p - self.knee).length > 0.075 * k:
            return None
        angle = self.shin.angle(p)
        if abs(angle) < 65:
            return "knee"
        if abs(angle) < 115:
            return "lateral_knee" if angle > 0 else "medial_knee"
        if abs(angle) < 145:
            return "posterior_knee"
        return "popliteal_fossa"

    def leg(self, p: Vector, n: Vector) -> str:
        k = self.k
        knee = self.knee_zone(p)
        if knee:
            return knee
        ankle = self.ankle_zone(p)
        if ankle:
            return ankle
        angle = self.shin.angle(p)
        t = self.shin.along(p)
        if abs(angle) < 60:
            return "anterior_leg"
        if abs(angle) > 110:
            return "sural" if t < 0.62 else "posterior_leg"
        return "lower_leg"

    def ankle_zone(self, p: Vector) -> str | None:
        k = self.k
        if (p - self.ankle).length > 0.06 * k:
            return None
        angle = self.shin.angle(p)
        if abs(angle) < 55:
            return "anterior_ankle"
        if abs(angle) > 150:
            return "posterior_ankle"
        if 105 < angle <= 150:
            return "lateral_retromalleolar"
        if -150 <= angle < -105:
            return "medial_retromalleolar"
        return "ankle"

    def foot(self, p: Vector, n: Vector) -> str:
        k = self.k
        ankle = self.ankle_zone(p)
        if ankle and p.y > self.ankle.y - 0.01 * k:
            return ankle
        length = self.foot_front - self.heel_back
        u = (p.z - self.heel_back) / length
        lateral = p.x > self.foot_x
        plantar = n.y < -0.35
        dorsal = n.y > 0.35
        if u < 0.27:
            return "heel"
        if dorsal:
            return "foot_dorsum"
        if not plantar:
            return "lateral_foot_border" if lateral else "medial_foot_border"
        offset = (p.x - self.foot_x) / self.foot_width
        if u < 0.6:
            if offset > 0.05:
                return "lateral_sole"
            return "longitudinal_arch" if offset > -0.2 else "medial_sole"
        if u < 0.76:
            return "proximal_transverse_arch"
        if u < 0.9:
            return "metatarsal"
        return "distal_transverse_arch"
