"""The zones of the 3D body: one list, used by the Blender export (export_body.py) and by
sync_zones.py, which writes the backend enum, the frontend lists and the translations.

Regions follow the surface anatomy terms of the Terminologia Anatomica (TA98, IFAA), cut
down to what a surface mesh can tell apart. Paired zones exist on the left and the right
("left_" and "right_" in front of the id; the figure's left is +x).
"""

# system imports
from dataclasses import dataclass


@dataclass(frozen=True)
class Zone:
    id: str
    group: str
    en: str
    fr: str


ZONES: list[Zone] = []
GROUPS: dict[str, tuple[str, str]] = {}


def group(key: str, en: str, fr: str) -> str:
    GROUPS[key] = (en, fr)
    return key


def one(group_key: str, zone_id: str, en: str, fr: str) -> None:
    ZONES.append(Zone(zone_id, group_key, en, fr))


def sided(side: str, key: str, zone_id: str, en: str, fr: str, feminine: bool) -> Zone:
    """One side of a paired zone; the side goes before any detail in brackets."""
    word = "gauche" if side == "left" else ("droite" if feminine else "droit")
    name = fr.replace(" (", f" {word} (", 1) if " (" in fr else f"{fr} {word}"
    return Zone(f"{side}_{zone_id}", key, f"{side.capitalize()} {en[0].lower() + en[1:]}", name)


def both(key: str, zone_id: str, en: str, fr: str, feminine: bool) -> None:
    """The zone on both sides."""
    ZONES.extend(sided(side, key, zone_id, en, fr, feminine) for side in ("left", "right"))


# ------------------------------------------------------------------ head
skull = group("skull", "Skull", "Crâne")
one(skull, "frontal", "Frontal region (forehead)", "Région frontale (front)")
both(skull, "parietal", "Parietal region", "Région pariétale", True)
one(skull, "occipital", "Occipital region", "Région occipitale")
both(skull, "temporal", "Temporal region (temple)", "Région temporale (tempe)", True)
both(skull, "ear", "Ear (auricular region)", "Oreille (région auriculaire)", True)
both(skull, "mastoid", "Mastoid region", "Région mastoïdienne", True)

face = group("face", "Face", "Visage")
both(face, "eye", "Eye (orbital region)", "Œil (région orbitaire)", False)
both(face, "suprapalpebral", "Suprapalpebral groove", "Sillon sus-palpébral", False)
both(face, "infrapalpebral", "Infrapalpebral groove", "Sillon sous-palpébral", False)
both(face, "infraorbital", "Infraorbital region", "Région infra-orbitaire", True)
both(face, "buccal", "Cheek (buccal region)", "Joue (région buccale)", True)
both(face, "zygomatic", "Cheekbone (zygomatic region)", "Pommette (région zygomatique)", True)
both(face, "parotid", "Parotid region", "Région parotido-massétérine", True)
both(face, "nasolabial", "Nasolabial groove", "Sillon nasolabial", False)
both(face, "jaw", "Jaw (mandible)", "Mâchoire (mandibule)", True)
one(face, "upper_lip", "Upper lip", "Lèvre supérieure")
one(face, "lower_lip", "Lower lip", "Lèvre inférieure")
one(face, "mouth", "Mouth (oral cleft)", "Bouche (fente orale)")
one(face, "mentolabial", "Mentolabial groove", "Sillon mentolabial")
one(face, "mental", "Chin (mental region)", "Menton (région mentonnière)")

nose = group("nose", "Nose", "Nez")
one(nose, "nose_root", "Nasal root", "Racine du nez")
one(nose, "nose_dorsum", "Nasal dorsum (bridge)", "Dos du nez")
one(nose, "nose_tip", "Nasal tip", "Pointe du nez")
both(nose, "nose_side", "Nasal side wall", "Paroi latérale du nez", True)
both(nose, "nose_wing", "Nasal wing (ala)", "Aile du nez", True)
one(nose, "columella", "Columella", "Columelle")
both(nose, "nostril", "Nostril", "Narine", True)

# ------------------------------------------------------------------ neck
front_neck = group("neck_front", "Neck, front", "Cou, face antérieure")
one(front_neck, "anterior_neck", "Anterior cervical region", "Région cervicale antérieure")
one(front_neck, "submental_triangle", "Submental triangle", "Trigone submentonnier")
both(front_neck, "submandibular_triangle", "Submandibular triangle", "Trigone submandibulaire", False)
both(front_neck, "carotid_triangle", "Carotid triangle", "Trigone carotidien", False)
both(front_neck, "muscular_triangle", "Muscular triangle", "Trigone musculaire", False)
side_neck = group("neck_side", "Neck, sides and back", "Cou, côtés et nuque")
both(side_neck, "sternocleidomastoid", "Sternocleidomastoid region", "Région sterno-cléido-mastoïdienne", True)
both(side_neck, "lesser_supraclavicular_fossa", "Lesser supraclavicular fossa", "Petite fosse supraclaviculaire", True)
both(side_neck, "lateral_neck", "Lateral cervical region", "Région cervicale latérale", True)
both(side_neck, "omoclavicular_triangle", "Omoclavicular triangle", "Trigone omo-claviculaire", False)
both(side_neck, "greater_supraclavicular_fossa", "Greater supraclavicular fossa", "Grande fosse supraclaviculaire", True)
one(side_neck, "nape", "Posterior cervical region (nape)", "Région cervicale postérieure (nuque)")

# ------------------------------------------------------------------ trunk
chest = group("chest", "Chest", "Thorax")
one(chest, "sternum", "Presternal region", "Région présternale")
both(chest, "infraclavicular_fossa", "Infraclavicular fossa", "Fosse infra-claviculaire", True)
both(chest, "clavipectoral_triangle", "Clavipectoral triangle", "Trigone clavi-pectoral", False)
both(chest, "chest", "Pectoral region", "Région pectorale", True)
both(chest, "lateral_pectoral", "Lateral pectoral region", "Région pectorale latérale", True)
both(chest, "mammary", "Mammary region", "Région mammaire", True)
both(chest, "inframammary", "Inframammary region", "Région sous-mammaire", True)
both(chest, "axillary_region", "Axillary region", "Région axillaire", True)
both(chest, "axillary_fossa", "Axillary fossa (armpit)", "Creux axillaire (aisselle)", False)

abdomen = group("abdomen", "Abdomen", "Abdomen")
both(abdomen, "hypochondrium", "Hypochondrium", "Hypocondre", False)
one(abdomen, "epigastric", "Epigastric region", "Région épigastrique")
both(abdomen, "flank", "Flank", "Flanc", False)
one(abdomen, "umbilical", "Umbilical region", "Région ombilicale")
both(abdomen, "inguinal", "Groin (inguinal region)", "Aine (région inguinale)", True)
one(abdomen, "pubic", "Pubic region", "Région pubienne")

back = group("back", "Back", "Dos")
one(back, "vertebral", "Vertebral region", "Région vertébrale")
one(back, "sacral", "Sacral region", "Région sacrale")
one(back, "coccygeal_foveola", "Coccygeal foveola", "Fossette coccygienne")
both(back, "scapular", "Scapular region", "Région scapulaire", True)
both(back, "auscultation_triangle", "Triangle of auscultation", "Triangle de l’auscultation", False)
both(back, "infrascapular", "Infrascapular region", "Région infrascapulaire", True)
both(back, "lumbar", "Lumbar region", "Région lombaire", True)
both(back, "superior_lumbar_triangle", "Superior lumbar triangle", "Trigone lombaire supérieur", False)
both(back, "inferior_lumbar_triangle", "Inferior lumbar triangle", "Trigone lombaire inférieur", False)

perineum = group("perineum", "Perineum", "Périnée")
one(perineum, "perineal_region", "Perineal region", "Région périnéale")
one(perineum, "anal_triangle", "Anal triangle", "Trigone anal")
one(perineum, "urogenital_triangle", "Urogenital triangle", "Trigone urogénital")

# ------------------------------------------------------------------ arms
FINGERS = (
    ("thumb", "thumb", "Pouce", ("proximal", "distal")),
    ("index", "index finger", "Index", ("proximal", "middle", "distal")),
    ("middle", "middle finger", "Majeur", ("proximal", "middle", "distal")),
    ("ring", "ring finger", "Annulaire", ("proximal", "middle", "distal")),
    ("little", "little finger", "Auriculaire", ("proximal", "middle", "distal")),
)
PHALANX_FR = {"proximal": "proximale", "middle": "moyenne", "distal": "distale"}
SURFACE = {"palmar": ("palmar side", "face palmaire"), "dorsal": ("dorsal side", "face dorsale")}

for side in ("left", "right"):
    arm = group(f"{side}_arm", f"{side.capitalize()} shoulder and arm",
                f"Épaule et bras {'gauche' if side == 'left' else 'droit'}")
    elbow = group(f"{side}_forearm", f"{side.capitalize()} elbow and forearm",
                  f"Coude et avant-bras {'gauche' if side == 'left' else 'droit'}")
    hand = group(f"{side}_hand", f"{side.capitalize()} wrist and hand",
                 f"Poignet et main {'gauche' if side == 'left' else 'droite'}")
    fingers = group(f"{side}_fingers", f"{side.capitalize()} fingers",
                    f"Doigts de la main {'gauche' if side == 'left' else 'droite'}")
    for groups, zone_id, en, fr, fem in (
        (arm, "shoulder", "Shoulder (deltoid region)", "Épaule (région deltoïdienne)", True),
        (arm, "anterior_arm", "Anterior arm", "Face antérieure du bras", True),
        (arm, "posterior_arm", "Posterior arm", "Face postérieure du bras", True),
        (arm, "lateral_bicipital_groove", "Lateral bicipital groove", "Sillon bicipital latéral", False),
        (arm, "medial_bicipital_groove", "Medial bicipital groove", "Sillon bicipital médial", False),
        (elbow, "elbow", "Elbow (cubital region)", "Coude (région cubitale)", False),
        (elbow, "anterior_elbow", "Anterior elbow", "Face antérieure du coude", True),
        (elbow, "cubital_fossa", "Cubital fossa (elbow crease)", "Fosse cubitale (pli du coude)", True),
        (elbow, "posterior_elbow", "Posterior elbow", "Face postérieure du coude", True),
        (elbow, "anterior_forearm", "Anterior forearm", "Face antérieure de l’avant-bras", True),
        (elbow, "posterior_forearm", "Posterior forearm", "Face postérieure de l’avant-bras", True),
        (elbow, "radial_border", "Radial border of forearm", "Bord radial de l’avant-bras", False),
        (elbow, "ulnar_border", "Ulnar border of forearm", "Bord ulnaire de l’avant-bras", False),
        (hand, "wrist", "Wrist (carpal region)", "Poignet (région carpienne)", False),
        (hand, "anterior_wrist", "Anterior wrist", "Face antérieure du poignet", True),
        (hand, "posterior_wrist", "Posterior wrist", "Face postérieure du poignet", True),
        (hand, "palm", "Palm", "Paume", True),
        (hand, "hand_dorsum", "Dorsum of hand", "Dos de la main", False),
        (hand, "thenar_eminence", "Thenar eminence", "Éminence thénar", True),
        (hand, "hypothenar_eminence", "Hypothenar eminence", "Éminence hypothénar", True),
        (hand, "metacarpal", "Metacarpal region", "Région métacarpienne", True),
        (hand, "hand", "Hand (sides)", "Main (bords)", True),
    ):
        ZONES.append(sided(side, groups, zone_id, en, fr, fem))
    for finger, en, fr, phalanges in FINGERS:
        for phalanx in phalanges:
            for surface, (surface_en, surface_fr) in SURFACE.items():
                ZONES.append(Zone(
                    f"{side}_{finger}_{phalanx}_{surface}", fingers,
                    f"{side.capitalize()} {en}, {phalanx} phalanx, {surface_en}",
                    f"{fr} {'gauche' if side == 'left' else 'droit'}, phalange {PHALANX_FR[phalanx]}, {surface_fr}",
                ))

# ------------------------------------------------------------------ legs
one(back, "intergluteal_cleft", "Intergluteal cleft", "Sillon interfessier")
TOES = (
    ("big_toe", "big toe", "Gros orteil"),
    ("second_toe", "second toe", "Deuxième orteil"),
    ("third_toe", "third toe", "Troisième orteil"),
    ("fourth_toe", "fourth toe", "Quatrième orteil"),
    ("little_toe", "little toe", "Petit orteil"),
)
for side in ("left", "right"):
    gauche = "gauche" if side == "left" else "droit"
    gauche_f = "gauche" if side == "left" else "droite"
    hip = group(f"{side}_hip", f"{side.capitalize()} buttock and hip", f"Fesse et hanche {gauche_f}")
    thigh = group(f"{side}_thigh", f"{side.capitalize()} thigh and knee", f"Cuisse et genou {gauche}")
    leg = group(f"{side}_leg", f"{side.capitalize()} leg and ankle", f"Jambe et cheville {gauche_f}")
    foot = group(f"{side}_foot", f"{side.capitalize()} foot", f"Pied {gauche}")
    toes = group(f"{side}_toes", f"{side.capitalize()} toes", f"Orteils du pied {gauche}")
    for groups, zone_id, en, fr, fem in (
        (hip, "buttock", "Gluteal region (buttock)", "Région fessière (fesse)", True),
        (hip, "gluteal_fold", "Gluteal fold", "Pli fessier", False),
        (hip, "hip", "Hip (trochanteric region)", "Hanche (région trochantérienne)", True),
        (thigh, "anterior_thigh", "Anterior thigh", "Face antérieure de la cuisse", True),
        (thigh, "posterior_thigh", "Posterior thigh", "Face postérieure de la cuisse", True),
        (thigh, "femoral_triangle", "Femoral triangle", "Triangle fémoral", False),
        (thigh, "thigh", "Thigh (sides)", "Cuisse (côtés)", True),
        (thigh, "knee", "Knee (anterior knee)", "Genou (face antérieure)", False),
        (thigh, "lateral_knee", "Lateral knee", "Face latérale du genou", True),
        (thigh, "medial_knee", "Medial knee", "Face médiale du genou", True),
        (thigh, "posterior_knee", "Posterior knee", "Face postérieure du genou", True),
        (thigh, "popliteal_fossa", "Popliteal fossa", "Creux poplité", False),
        (leg, "anterior_leg", "Anterior leg (shin)", "Face antérieure de la jambe (tibia)", True),
        (leg, "sural", "Calf (sural region)", "Mollet (région surale)", False),
        (leg, "posterior_leg", "Posterior leg (lower)", "Face postérieure de la jambe (bas)", True),
        (leg, "lower_leg", "Leg (sides)", "Jambe (côtés)", True),
        (leg, "ankle", "Ankle (tarsal region)", "Cheville (région tarsienne)", True),
        (leg, "anterior_ankle", "Anterior ankle", "Face antérieure de la cheville", True),
        (leg, "posterior_ankle", "Posterior ankle (Achilles)", "Face postérieure de la cheville (Achille)", True),
        (leg, "lateral_retromalleolar", "Lateral retromalleolar region", "Région rétro-malléolaire latérale", True),
        (leg, "medial_retromalleolar", "Medial retromalleolar region", "Région rétro-malléolaire médiale", True),
        (foot, "heel", "Heel", "Talon", False),
        (foot, "foot_dorsum", "Dorsum of foot (upper foot)", "Dos du pied (dessus)", False),
        (foot, "lateral_foot_border", "Lateral border of foot", "Bord latéral du pied", False),
        (foot, "medial_foot_border", "Medial border of foot", "Bord médial du pied", False),
        (foot, "longitudinal_arch", "Longitudinal arch (plantar arch)", "Voûte plantaire (arche longitudinale)", True),
        (foot, "lateral_sole", "Lateral part of sole", "Partie latérale de la plante", True),
        (foot, "medial_sole", "Medial part of sole", "Partie médiale de la plante", True),
        (foot, "proximal_transverse_arch", "Proximal transverse arch", "Arche transversale proximale", True),
        (foot, "metatarsal", "Metatarsal region (ball of foot)", "Région métatarsienne (avant-pied)", True),
        (foot, "distal_transverse_arch", "Distal transverse arch", "Arche transversale distale", True),
    ):
        ZONES.append(sided(side, groups, zone_id, en, fr, fem))
    for toe, en, fr in TOES:
        for surface, (surface_en, surface_fr) in (("dorsal", ("dorsal side", "face dorsale")),
                                                  ("plantar", ("plantar side", "face plantaire"))):
            ZONES.append(Zone(f"{side}_{toe}_{surface}", toes,
                              f"{side.capitalize()} {en}, {surface_en}",
                              f"{fr} {gauche}, {surface_fr}"))

# ------------------------------------------------------------------ older names
# Zones saved before the finer ones existed stay valid; each shows as its nearest zone.
LEGACY: dict[str, str] = {
    "head": "frontal",
    "neck": "anterior_neck",
    "nose": "nose_dorsum",
    "abdomen": "umbilical",
    "pelvis": "pubic",
    "upper_back": "vertebral",
    "lower_back": "vertebral",
}
for _side in ("left", "right"):
    LEGACY[f"{_side}_foot"] = f"{_side}_foot_dorsum"
    LEGACY[f"{_side}_upper_arm"] = f"{_side}_anterior_arm"
    LEGACY[f"{_side}_forearm"] = f"{_side}_anterior_forearm"
    for _toe, _, _ in TOES:
        LEGACY[f"{_side}_{_toe}"] = f"{_side}_{_toe}_dorsal"
    for _finger, _, _, _phalanges in FINGERS:
        for _phalanx in _phalanges:
            LEGACY[f"{_side}_{_finger}_{_phalanx}"] = f"{_side}_{_finger}_{_phalanx}_dorsal"
LEGACY["jaw"] = "left_jaw"  # the old jaw had no side

# Labels of the older names, as they were shown (English, French).
LEGACY_LABELS: dict[str, tuple[str, str]] = {
    "head": ("Head", "Tête"),
    "neck": ("Neck", "Nuque"),
    "nose": ("Nose", "Nez"),
    "abdomen": ("Abdomen", "Abdomen"),
    "pelvis": ("Pelvis", "Bassin"),
    "upper_back": ("Upper back", "Haut du dos"),
    "lower_back": ("Lower back", "Région lombaire"),
    "left_foot": ("Left foot", "Pied gauche"),
    "left_upper_arm": ("Left upper arm", "Bras gauche"),
    "left_forearm": ("Left forearm", "Avant-bras gauche"),
    "left_big_toe": ("Left big toe", "Gros orteil gauche"),
    "left_second_toe": ("Left second toe", "Deuxième orteil gauche"),
    "left_third_toe": ("Left third toe", "Troisième orteil gauche"),
    "left_fourth_toe": ("Left fourth toe", "Quatrième orteil gauche"),
    "left_little_toe": ("Left little toe", "Petit orteil gauche"),
    "left_thumb_proximal": ("Left thumb, proximal phalanx", "Pouce gauche, phalange proximale"),
    "left_thumb_distal": ("Left thumb, distal phalanx", "Pouce gauche, phalange distale"),
    "left_index_proximal": ("Left index finger, proximal phalanx", "Index gauche, phalange proximale"),
    "left_index_middle": ("Left index finger, middle phalanx", "Index gauche, phalange moyenne"),
    "left_index_distal": ("Left index finger, distal phalanx", "Index gauche, phalange distale"),
    "left_middle_proximal": ("Left middle finger, proximal phalanx", "Majeur gauche, phalange proximale"),
    "left_middle_middle": ("Left middle finger, middle phalanx", "Majeur gauche, phalange moyenne"),
    "left_middle_distal": ("Left middle finger, distal phalanx", "Majeur gauche, phalange distale"),
    "left_ring_proximal": ("Left ring finger, proximal phalanx", "Annulaire gauche, phalange proximale"),
    "left_ring_middle": ("Left ring finger, middle phalanx", "Annulaire gauche, phalange moyenne"),
    "left_ring_distal": ("Left ring finger, distal phalanx", "Annulaire gauche, phalange distale"),
    "left_little_proximal": ("Left little finger, proximal phalanx", "Auriculaire gauche, phalange proximale"),
    "left_little_middle": ("Left little finger, middle phalanx", "Auriculaire gauche, phalange moyenne"),
    "left_little_distal": ("Left little finger, distal phalanx", "Auriculaire gauche, phalange distale"),
    "right_foot": ("Right foot", "Pied droit"),
    "right_upper_arm": ("Right upper arm", "Bras droit"),
    "right_forearm": ("Right forearm", "Avant-bras droit"),
    "right_big_toe": ("Right big toe", "Gros orteil droit"),
    "right_second_toe": ("Right second toe", "Deuxième orteil droit"),
    "right_third_toe": ("Right third toe", "Troisième orteil droit"),
    "right_fourth_toe": ("Right fourth toe", "Quatrième orteil droit"),
    "right_little_toe": ("Right little toe", "Petit orteil droit"),
    "right_thumb_proximal": ("Right thumb, proximal phalanx", "Pouce droit, phalange proximale"),
    "right_thumb_distal": ("Right thumb, distal phalanx", "Pouce droit, phalange distale"),
    "right_index_proximal": ("Right index finger, proximal phalanx", "Index droit, phalange proximale"),
    "right_index_middle": ("Right index finger, middle phalanx", "Index droit, phalange moyenne"),
    "right_index_distal": ("Right index finger, distal phalanx", "Index droit, phalange distale"),
    "right_middle_proximal": ("Right middle finger, proximal phalanx", "Majeur droit, phalange proximale"),
    "right_middle_middle": ("Right middle finger, middle phalanx", "Majeur droit, phalange moyenne"),
    "right_middle_distal": ("Right middle finger, distal phalanx", "Majeur droit, phalange distale"),
    "right_ring_proximal": ("Right ring finger, proximal phalanx", "Annulaire droit, phalange proximale"),
    "right_ring_middle": ("Right ring finger, middle phalanx", "Annulaire droit, phalange moyenne"),
    "right_ring_distal": ("Right ring finger, distal phalanx", "Annulaire droit, phalange distale"),
    "right_little_proximal": ("Right little finger, proximal phalanx", "Auriculaire droit, phalange proximale"),
    "right_little_middle": ("Right little finger, middle phalanx", "Auriculaire droit, phalange moyenne"),
    "right_little_distal": ("Right little finger, distal phalanx", "Auriculaire droit, phalange distale"),
    "jaw": ("Jaw", "Mâchoire"),
}

IDS = [z.id for z in ZONES]
assert len(IDS) == len(set(IDS)), [i for i in IDS if IDS.count(i) > 1]
assert not set(LEGACY) & set(IDS), set(LEGACY) & set(IDS)
assert set(LEGACY.values()) <= set(IDS)
