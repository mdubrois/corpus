"""Health records: everything the digital twin is made of.

Records are linked to a pseudonymous twin id only, never to a name or an email.
"""

# system imports
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from math import isfinite
from typing import Any, Literal

# local imports
from app.domain.errors import InvalidInput, NotFound
from app.domain.investigation import Turn

MAX_NAME = 200
MAX_TEXT = 2000
MAX_NOTE = 8000
"""A note can sum up a whole discussion with the health agent."""
MAX_UNIT = 20
MAX_LOCATION = 300
MAX_LINKS = 50
MAX_INGREDIENTS = 100
MAX_SEVERITY = 10
MAX_RECORDS_PER_TWIN = 5000
MAX_SEQUENCE = 500
"""Images in one document."""
MAX_DOCUMENT_BYTES = 200 * 1024 * 1024
MAX_STORAGE_PER_TWIN = 1024 * 1024 * 1024
"""All the documents of a twin: an export must fit in one download."""
MAX_DOCUMENT_TEXT = 200_000
"""Characters of the text read in a document."""
MAX_READ_PAGES = 100
"""Pages of a PDF, or images of a sequence, whose text is read."""
PART_BYTES = 4 * 1024 * 1024
"""Below the 4.5 MB that Vercel accepts. Never change it: stored files are cut so."""
_CLOCK_SKEW = timedelta(minutes=5)
PIN_RANGE = 2.0
"""Pins are in the 3D model's space, in metres: the figure is about 1.8 m tall."""


class BodyZone(StrEnum):
    """Zones of the body view. Values are English anatomical terms, after the surface
    anatomy of the Terminologia Anatomica; the right side is the person's right. The
    last ones are older names, kept so that saved entries stay valid."""

    FRONTAL = "frontal"
    LEFT_PARIETAL = "left_parietal"
    RIGHT_PARIETAL = "right_parietal"
    OCCIPITAL = "occipital"
    LEFT_TEMPORAL = "left_temporal"
    RIGHT_TEMPORAL = "right_temporal"
    LEFT_EAR = "left_ear"
    RIGHT_EAR = "right_ear"
    LEFT_MASTOID = "left_mastoid"
    RIGHT_MASTOID = "right_mastoid"
    LEFT_EYE = "left_eye"
    RIGHT_EYE = "right_eye"
    LEFT_SUPRAPALPEBRAL = "left_suprapalpebral"
    RIGHT_SUPRAPALPEBRAL = "right_suprapalpebral"
    LEFT_INFRAPALPEBRAL = "left_infrapalpebral"
    RIGHT_INFRAPALPEBRAL = "right_infrapalpebral"
    LEFT_INFRAORBITAL = "left_infraorbital"
    RIGHT_INFRAORBITAL = "right_infraorbital"
    LEFT_BUCCAL = "left_buccal"
    RIGHT_BUCCAL = "right_buccal"
    LEFT_ZYGOMATIC = "left_zygomatic"
    RIGHT_ZYGOMATIC = "right_zygomatic"
    LEFT_PAROTID = "left_parotid"
    RIGHT_PAROTID = "right_parotid"
    LEFT_NASOLABIAL = "left_nasolabial"
    RIGHT_NASOLABIAL = "right_nasolabial"
    LEFT_JAW = "left_jaw"
    RIGHT_JAW = "right_jaw"
    UPPER_LIP = "upper_lip"
    LOWER_LIP = "lower_lip"
    MOUTH = "mouth"
    MENTOLABIAL = "mentolabial"
    MENTAL = "mental"
    NOSE_ROOT = "nose_root"
    NOSE_DORSUM = "nose_dorsum"
    NOSE_TIP = "nose_tip"
    LEFT_NOSE_SIDE = "left_nose_side"
    RIGHT_NOSE_SIDE = "right_nose_side"
    LEFT_NOSE_WING = "left_nose_wing"
    RIGHT_NOSE_WING = "right_nose_wing"
    COLUMELLA = "columella"
    LEFT_NOSTRIL = "left_nostril"
    RIGHT_NOSTRIL = "right_nostril"
    ANTERIOR_NECK = "anterior_neck"
    SUBMENTAL_TRIANGLE = "submental_triangle"
    LEFT_SUBMANDIBULAR_TRIANGLE = "left_submandibular_triangle"
    RIGHT_SUBMANDIBULAR_TRIANGLE = "right_submandibular_triangle"
    LEFT_CAROTID_TRIANGLE = "left_carotid_triangle"
    RIGHT_CAROTID_TRIANGLE = "right_carotid_triangle"
    LEFT_MUSCULAR_TRIANGLE = "left_muscular_triangle"
    RIGHT_MUSCULAR_TRIANGLE = "right_muscular_triangle"
    LEFT_STERNOCLEIDOMASTOID = "left_sternocleidomastoid"
    RIGHT_STERNOCLEIDOMASTOID = "right_sternocleidomastoid"
    LEFT_LESSER_SUPRACLAVICULAR_FOSSA = "left_lesser_supraclavicular_fossa"
    RIGHT_LESSER_SUPRACLAVICULAR_FOSSA = "right_lesser_supraclavicular_fossa"
    LEFT_LATERAL_NECK = "left_lateral_neck"
    RIGHT_LATERAL_NECK = "right_lateral_neck"
    LEFT_OMOCLAVICULAR_TRIANGLE = "left_omoclavicular_triangle"
    RIGHT_OMOCLAVICULAR_TRIANGLE = "right_omoclavicular_triangle"
    LEFT_GREATER_SUPRACLAVICULAR_FOSSA = "left_greater_supraclavicular_fossa"
    RIGHT_GREATER_SUPRACLAVICULAR_FOSSA = "right_greater_supraclavicular_fossa"
    NAPE = "nape"
    STERNUM = "sternum"
    LEFT_INFRACLAVICULAR_FOSSA = "left_infraclavicular_fossa"
    RIGHT_INFRACLAVICULAR_FOSSA = "right_infraclavicular_fossa"
    LEFT_CLAVIPECTORAL_TRIANGLE = "left_clavipectoral_triangle"
    RIGHT_CLAVIPECTORAL_TRIANGLE = "right_clavipectoral_triangle"
    LEFT_CHEST = "left_chest"
    RIGHT_CHEST = "right_chest"
    LEFT_LATERAL_PECTORAL = "left_lateral_pectoral"
    RIGHT_LATERAL_PECTORAL = "right_lateral_pectoral"
    LEFT_MAMMARY = "left_mammary"
    RIGHT_MAMMARY = "right_mammary"
    LEFT_INFRAMAMMARY = "left_inframammary"
    RIGHT_INFRAMAMMARY = "right_inframammary"
    LEFT_AXILLARY_REGION = "left_axillary_region"
    RIGHT_AXILLARY_REGION = "right_axillary_region"
    LEFT_AXILLARY_FOSSA = "left_axillary_fossa"
    RIGHT_AXILLARY_FOSSA = "right_axillary_fossa"
    LEFT_HYPOCHONDRIUM = "left_hypochondrium"
    RIGHT_HYPOCHONDRIUM = "right_hypochondrium"
    EPIGASTRIC = "epigastric"
    LEFT_FLANK = "left_flank"
    RIGHT_FLANK = "right_flank"
    UMBILICAL = "umbilical"
    LEFT_INGUINAL = "left_inguinal"
    RIGHT_INGUINAL = "right_inguinal"
    PUBIC = "pubic"
    VERTEBRAL = "vertebral"
    SACRAL = "sacral"
    COCCYGEAL_FOVEOLA = "coccygeal_foveola"
    LEFT_SCAPULAR = "left_scapular"
    RIGHT_SCAPULAR = "right_scapular"
    LEFT_AUSCULTATION_TRIANGLE = "left_auscultation_triangle"
    RIGHT_AUSCULTATION_TRIANGLE = "right_auscultation_triangle"
    LEFT_INFRASCAPULAR = "left_infrascapular"
    RIGHT_INFRASCAPULAR = "right_infrascapular"
    LEFT_LUMBAR = "left_lumbar"
    RIGHT_LUMBAR = "right_lumbar"
    LEFT_SUPERIOR_LUMBAR_TRIANGLE = "left_superior_lumbar_triangle"
    RIGHT_SUPERIOR_LUMBAR_TRIANGLE = "right_superior_lumbar_triangle"
    LEFT_INFERIOR_LUMBAR_TRIANGLE = "left_inferior_lumbar_triangle"
    RIGHT_INFERIOR_LUMBAR_TRIANGLE = "right_inferior_lumbar_triangle"
    PERINEAL_REGION = "perineal_region"
    ANAL_TRIANGLE = "anal_triangle"
    UROGENITAL_TRIANGLE = "urogenital_triangle"
    LEFT_SHOULDER = "left_shoulder"
    LEFT_ANTERIOR_ARM = "left_anterior_arm"
    LEFT_POSTERIOR_ARM = "left_posterior_arm"
    LEFT_LATERAL_BICIPITAL_GROOVE = "left_lateral_bicipital_groove"
    LEFT_MEDIAL_BICIPITAL_GROOVE = "left_medial_bicipital_groove"
    LEFT_ELBOW = "left_elbow"
    LEFT_ANTERIOR_ELBOW = "left_anterior_elbow"
    LEFT_CUBITAL_FOSSA = "left_cubital_fossa"
    LEFT_POSTERIOR_ELBOW = "left_posterior_elbow"
    LEFT_ANTERIOR_FOREARM = "left_anterior_forearm"
    LEFT_POSTERIOR_FOREARM = "left_posterior_forearm"
    LEFT_RADIAL_BORDER = "left_radial_border"
    LEFT_ULNAR_BORDER = "left_ulnar_border"
    LEFT_WRIST = "left_wrist"
    LEFT_ANTERIOR_WRIST = "left_anterior_wrist"
    LEFT_POSTERIOR_WRIST = "left_posterior_wrist"
    LEFT_PALM = "left_palm"
    LEFT_HAND_DORSUM = "left_hand_dorsum"
    LEFT_THENAR_EMINENCE = "left_thenar_eminence"
    LEFT_HYPOTHENAR_EMINENCE = "left_hypothenar_eminence"
    LEFT_METACARPAL = "left_metacarpal"
    LEFT_HAND = "left_hand"
    LEFT_THUMB_PROXIMAL_PALMAR = "left_thumb_proximal_palmar"
    LEFT_THUMB_PROXIMAL_DORSAL = "left_thumb_proximal_dorsal"
    LEFT_THUMB_DISTAL_PALMAR = "left_thumb_distal_palmar"
    LEFT_THUMB_DISTAL_DORSAL = "left_thumb_distal_dorsal"
    LEFT_INDEX_PROXIMAL_PALMAR = "left_index_proximal_palmar"
    LEFT_INDEX_PROXIMAL_DORSAL = "left_index_proximal_dorsal"
    LEFT_INDEX_MIDDLE_PALMAR = "left_index_middle_palmar"
    LEFT_INDEX_MIDDLE_DORSAL = "left_index_middle_dorsal"
    LEFT_INDEX_DISTAL_PALMAR = "left_index_distal_palmar"
    LEFT_INDEX_DISTAL_DORSAL = "left_index_distal_dorsal"
    LEFT_MIDDLE_PROXIMAL_PALMAR = "left_middle_proximal_palmar"
    LEFT_MIDDLE_PROXIMAL_DORSAL = "left_middle_proximal_dorsal"
    LEFT_MIDDLE_MIDDLE_PALMAR = "left_middle_middle_palmar"
    LEFT_MIDDLE_MIDDLE_DORSAL = "left_middle_middle_dorsal"
    LEFT_MIDDLE_DISTAL_PALMAR = "left_middle_distal_palmar"
    LEFT_MIDDLE_DISTAL_DORSAL = "left_middle_distal_dorsal"
    LEFT_RING_PROXIMAL_PALMAR = "left_ring_proximal_palmar"
    LEFT_RING_PROXIMAL_DORSAL = "left_ring_proximal_dorsal"
    LEFT_RING_MIDDLE_PALMAR = "left_ring_middle_palmar"
    LEFT_RING_MIDDLE_DORSAL = "left_ring_middle_dorsal"
    LEFT_RING_DISTAL_PALMAR = "left_ring_distal_palmar"
    LEFT_RING_DISTAL_DORSAL = "left_ring_distal_dorsal"
    LEFT_LITTLE_PROXIMAL_PALMAR = "left_little_proximal_palmar"
    LEFT_LITTLE_PROXIMAL_DORSAL = "left_little_proximal_dorsal"
    LEFT_LITTLE_MIDDLE_PALMAR = "left_little_middle_palmar"
    LEFT_LITTLE_MIDDLE_DORSAL = "left_little_middle_dorsal"
    LEFT_LITTLE_DISTAL_PALMAR = "left_little_distal_palmar"
    LEFT_LITTLE_DISTAL_DORSAL = "left_little_distal_dorsal"
    RIGHT_SHOULDER = "right_shoulder"
    RIGHT_ANTERIOR_ARM = "right_anterior_arm"
    RIGHT_POSTERIOR_ARM = "right_posterior_arm"
    RIGHT_LATERAL_BICIPITAL_GROOVE = "right_lateral_bicipital_groove"
    RIGHT_MEDIAL_BICIPITAL_GROOVE = "right_medial_bicipital_groove"
    RIGHT_ELBOW = "right_elbow"
    RIGHT_ANTERIOR_ELBOW = "right_anterior_elbow"
    RIGHT_CUBITAL_FOSSA = "right_cubital_fossa"
    RIGHT_POSTERIOR_ELBOW = "right_posterior_elbow"
    RIGHT_ANTERIOR_FOREARM = "right_anterior_forearm"
    RIGHT_POSTERIOR_FOREARM = "right_posterior_forearm"
    RIGHT_RADIAL_BORDER = "right_radial_border"
    RIGHT_ULNAR_BORDER = "right_ulnar_border"
    RIGHT_WRIST = "right_wrist"
    RIGHT_ANTERIOR_WRIST = "right_anterior_wrist"
    RIGHT_POSTERIOR_WRIST = "right_posterior_wrist"
    RIGHT_PALM = "right_palm"
    RIGHT_HAND_DORSUM = "right_hand_dorsum"
    RIGHT_THENAR_EMINENCE = "right_thenar_eminence"
    RIGHT_HYPOTHENAR_EMINENCE = "right_hypothenar_eminence"
    RIGHT_METACARPAL = "right_metacarpal"
    RIGHT_HAND = "right_hand"
    RIGHT_THUMB_PROXIMAL_PALMAR = "right_thumb_proximal_palmar"
    RIGHT_THUMB_PROXIMAL_DORSAL = "right_thumb_proximal_dorsal"
    RIGHT_THUMB_DISTAL_PALMAR = "right_thumb_distal_palmar"
    RIGHT_THUMB_DISTAL_DORSAL = "right_thumb_distal_dorsal"
    RIGHT_INDEX_PROXIMAL_PALMAR = "right_index_proximal_palmar"
    RIGHT_INDEX_PROXIMAL_DORSAL = "right_index_proximal_dorsal"
    RIGHT_INDEX_MIDDLE_PALMAR = "right_index_middle_palmar"
    RIGHT_INDEX_MIDDLE_DORSAL = "right_index_middle_dorsal"
    RIGHT_INDEX_DISTAL_PALMAR = "right_index_distal_palmar"
    RIGHT_INDEX_DISTAL_DORSAL = "right_index_distal_dorsal"
    RIGHT_MIDDLE_PROXIMAL_PALMAR = "right_middle_proximal_palmar"
    RIGHT_MIDDLE_PROXIMAL_DORSAL = "right_middle_proximal_dorsal"
    RIGHT_MIDDLE_MIDDLE_PALMAR = "right_middle_middle_palmar"
    RIGHT_MIDDLE_MIDDLE_DORSAL = "right_middle_middle_dorsal"
    RIGHT_MIDDLE_DISTAL_PALMAR = "right_middle_distal_palmar"
    RIGHT_MIDDLE_DISTAL_DORSAL = "right_middle_distal_dorsal"
    RIGHT_RING_PROXIMAL_PALMAR = "right_ring_proximal_palmar"
    RIGHT_RING_PROXIMAL_DORSAL = "right_ring_proximal_dorsal"
    RIGHT_RING_MIDDLE_PALMAR = "right_ring_middle_palmar"
    RIGHT_RING_MIDDLE_DORSAL = "right_ring_middle_dorsal"
    RIGHT_RING_DISTAL_PALMAR = "right_ring_distal_palmar"
    RIGHT_RING_DISTAL_DORSAL = "right_ring_distal_dorsal"
    RIGHT_LITTLE_PROXIMAL_PALMAR = "right_little_proximal_palmar"
    RIGHT_LITTLE_PROXIMAL_DORSAL = "right_little_proximal_dorsal"
    RIGHT_LITTLE_MIDDLE_PALMAR = "right_little_middle_palmar"
    RIGHT_LITTLE_MIDDLE_DORSAL = "right_little_middle_dorsal"
    RIGHT_LITTLE_DISTAL_PALMAR = "right_little_distal_palmar"
    RIGHT_LITTLE_DISTAL_DORSAL = "right_little_distal_dorsal"
    INTERGLUTEAL_CLEFT = "intergluteal_cleft"
    LEFT_BUTTOCK = "left_buttock"
    LEFT_GLUTEAL_FOLD = "left_gluteal_fold"
    LEFT_HIP = "left_hip"
    LEFT_ANTERIOR_THIGH = "left_anterior_thigh"
    LEFT_POSTERIOR_THIGH = "left_posterior_thigh"
    LEFT_FEMORAL_TRIANGLE = "left_femoral_triangle"
    LEFT_THIGH = "left_thigh"
    LEFT_KNEE = "left_knee"
    LEFT_LATERAL_KNEE = "left_lateral_knee"
    LEFT_MEDIAL_KNEE = "left_medial_knee"
    LEFT_POSTERIOR_KNEE = "left_posterior_knee"
    LEFT_POPLITEAL_FOSSA = "left_popliteal_fossa"
    LEFT_ANTERIOR_LEG = "left_anterior_leg"
    LEFT_SURAL = "left_sural"
    LEFT_POSTERIOR_LEG = "left_posterior_leg"
    LEFT_LOWER_LEG = "left_lower_leg"
    LEFT_ANKLE = "left_ankle"
    LEFT_ANTERIOR_ANKLE = "left_anterior_ankle"
    LEFT_POSTERIOR_ANKLE = "left_posterior_ankle"
    LEFT_LATERAL_RETROMALLEOLAR = "left_lateral_retromalleolar"
    LEFT_MEDIAL_RETROMALLEOLAR = "left_medial_retromalleolar"
    LEFT_HEEL = "left_heel"
    LEFT_FOOT_DORSUM = "left_foot_dorsum"
    LEFT_LATERAL_FOOT_BORDER = "left_lateral_foot_border"
    LEFT_MEDIAL_FOOT_BORDER = "left_medial_foot_border"
    LEFT_LONGITUDINAL_ARCH = "left_longitudinal_arch"
    LEFT_LATERAL_SOLE = "left_lateral_sole"
    LEFT_MEDIAL_SOLE = "left_medial_sole"
    LEFT_PROXIMAL_TRANSVERSE_ARCH = "left_proximal_transverse_arch"
    LEFT_METATARSAL = "left_metatarsal"
    LEFT_DISTAL_TRANSVERSE_ARCH = "left_distal_transverse_arch"
    LEFT_BIG_TOE_DORSAL = "left_big_toe_dorsal"
    LEFT_BIG_TOE_PLANTAR = "left_big_toe_plantar"
    LEFT_SECOND_TOE_DORSAL = "left_second_toe_dorsal"
    LEFT_SECOND_TOE_PLANTAR = "left_second_toe_plantar"
    LEFT_THIRD_TOE_DORSAL = "left_third_toe_dorsal"
    LEFT_THIRD_TOE_PLANTAR = "left_third_toe_plantar"
    LEFT_FOURTH_TOE_DORSAL = "left_fourth_toe_dorsal"
    LEFT_FOURTH_TOE_PLANTAR = "left_fourth_toe_plantar"
    LEFT_LITTLE_TOE_DORSAL = "left_little_toe_dorsal"
    LEFT_LITTLE_TOE_PLANTAR = "left_little_toe_plantar"
    RIGHT_BUTTOCK = "right_buttock"
    RIGHT_GLUTEAL_FOLD = "right_gluteal_fold"
    RIGHT_HIP = "right_hip"
    RIGHT_ANTERIOR_THIGH = "right_anterior_thigh"
    RIGHT_POSTERIOR_THIGH = "right_posterior_thigh"
    RIGHT_FEMORAL_TRIANGLE = "right_femoral_triangle"
    RIGHT_THIGH = "right_thigh"
    RIGHT_KNEE = "right_knee"
    RIGHT_LATERAL_KNEE = "right_lateral_knee"
    RIGHT_MEDIAL_KNEE = "right_medial_knee"
    RIGHT_POSTERIOR_KNEE = "right_posterior_knee"
    RIGHT_POPLITEAL_FOSSA = "right_popliteal_fossa"
    RIGHT_ANTERIOR_LEG = "right_anterior_leg"
    RIGHT_SURAL = "right_sural"
    RIGHT_POSTERIOR_LEG = "right_posterior_leg"
    RIGHT_LOWER_LEG = "right_lower_leg"
    RIGHT_ANKLE = "right_ankle"
    RIGHT_ANTERIOR_ANKLE = "right_anterior_ankle"
    RIGHT_POSTERIOR_ANKLE = "right_posterior_ankle"
    RIGHT_LATERAL_RETROMALLEOLAR = "right_lateral_retromalleolar"
    RIGHT_MEDIAL_RETROMALLEOLAR = "right_medial_retromalleolar"
    RIGHT_HEEL = "right_heel"
    RIGHT_FOOT_DORSUM = "right_foot_dorsum"
    RIGHT_LATERAL_FOOT_BORDER = "right_lateral_foot_border"
    RIGHT_MEDIAL_FOOT_BORDER = "right_medial_foot_border"
    RIGHT_LONGITUDINAL_ARCH = "right_longitudinal_arch"
    RIGHT_LATERAL_SOLE = "right_lateral_sole"
    RIGHT_MEDIAL_SOLE = "right_medial_sole"
    RIGHT_PROXIMAL_TRANSVERSE_ARCH = "right_proximal_transverse_arch"
    RIGHT_METATARSAL = "right_metatarsal"
    RIGHT_DISTAL_TRANSVERSE_ARCH = "right_distal_transverse_arch"
    RIGHT_BIG_TOE_DORSAL = "right_big_toe_dorsal"
    RIGHT_BIG_TOE_PLANTAR = "right_big_toe_plantar"
    RIGHT_SECOND_TOE_DORSAL = "right_second_toe_dorsal"
    RIGHT_SECOND_TOE_PLANTAR = "right_second_toe_plantar"
    RIGHT_THIRD_TOE_DORSAL = "right_third_toe_dorsal"
    RIGHT_THIRD_TOE_PLANTAR = "right_third_toe_plantar"
    RIGHT_FOURTH_TOE_DORSAL = "right_fourth_toe_dorsal"
    RIGHT_FOURTH_TOE_PLANTAR = "right_fourth_toe_plantar"
    RIGHT_LITTLE_TOE_DORSAL = "right_little_toe_dorsal"
    RIGHT_LITTLE_TOE_PLANTAR = "right_little_toe_plantar"
    HEAD = "head"
    NECK = "neck"
    NOSE = "nose"
    ABDOMEN = "abdomen"
    PELVIS = "pelvis"
    UPPER_BACK = "upper_back"
    LOWER_BACK = "lower_back"
    LEFT_FOOT = "left_foot"
    LEFT_UPPER_ARM = "left_upper_arm"
    LEFT_FOREARM = "left_forearm"
    LEFT_BIG_TOE = "left_big_toe"
    LEFT_SECOND_TOE = "left_second_toe"
    LEFT_THIRD_TOE = "left_third_toe"
    LEFT_FOURTH_TOE = "left_fourth_toe"
    LEFT_LITTLE_TOE = "left_little_toe"
    LEFT_THUMB_PROXIMAL = "left_thumb_proximal"
    LEFT_THUMB_DISTAL = "left_thumb_distal"
    LEFT_INDEX_PROXIMAL = "left_index_proximal"
    LEFT_INDEX_MIDDLE = "left_index_middle"
    LEFT_INDEX_DISTAL = "left_index_distal"
    LEFT_MIDDLE_PROXIMAL = "left_middle_proximal"
    LEFT_MIDDLE_MIDDLE = "left_middle_middle"
    LEFT_MIDDLE_DISTAL = "left_middle_distal"
    LEFT_RING_PROXIMAL = "left_ring_proximal"
    LEFT_RING_MIDDLE = "left_ring_middle"
    LEFT_RING_DISTAL = "left_ring_distal"
    LEFT_LITTLE_PROXIMAL = "left_little_proximal"
    LEFT_LITTLE_MIDDLE = "left_little_middle"
    LEFT_LITTLE_DISTAL = "left_little_distal"
    RIGHT_FOOT = "right_foot"
    RIGHT_UPPER_ARM = "right_upper_arm"
    RIGHT_FOREARM = "right_forearm"
    RIGHT_BIG_TOE = "right_big_toe"
    RIGHT_SECOND_TOE = "right_second_toe"
    RIGHT_THIRD_TOE = "right_third_toe"
    RIGHT_FOURTH_TOE = "right_fourth_toe"
    RIGHT_LITTLE_TOE = "right_little_toe"
    RIGHT_THUMB_PROXIMAL = "right_thumb_proximal"
    RIGHT_THUMB_DISTAL = "right_thumb_distal"
    RIGHT_INDEX_PROXIMAL = "right_index_proximal"
    RIGHT_INDEX_MIDDLE = "right_index_middle"
    RIGHT_INDEX_DISTAL = "right_index_distal"
    RIGHT_MIDDLE_PROXIMAL = "right_middle_proximal"
    RIGHT_MIDDLE_MIDDLE = "right_middle_middle"
    RIGHT_MIDDLE_DISTAL = "right_middle_distal"
    RIGHT_RING_PROXIMAL = "right_ring_proximal"
    RIGHT_RING_MIDDLE = "right_ring_middle"
    RIGHT_RING_DISTAL = "right_ring_distal"
    RIGHT_LITTLE_PROXIMAL = "right_little_proximal"
    RIGHT_LITTLE_MIDDLE = "right_little_middle"
    RIGHT_LITTLE_DISTAL = "right_little_distal"
    JAW = "jaw"


class Metric(StrEnum):
    RESTING_HEART_RATE = "resting_heart_rate"
    SLEEP_HOURS = "sleep_hours"
    DEEP_SLEEP_HOURS = "deep_sleep_hours"
    REM_SLEEP_HOURS = "rem_sleep_hours"
    AWAKE_MINUTES = "awake_minutes"
    SLEEP_SCORE = "sleep_score"
    STEPS = "steps"
    ACTIVE_CALORIES = "active_calories"
    INTENSITY_MINUTES = "intensity_minutes"
    STRESS = "stress"
    BODY_BATTERY = "body_battery"
    RESPIRATION = "respiration"
    SPO2 = "spo2"
    WEIGHT = "weight"
    HEIGHT = "height"
    FAT_RATIO = "fat_ratio"
    FAT_MASS = "fat_mass"
    FAT_FREE_MASS = "fat_free_mass"
    MUSCLE_MASS = "muscle_mass"
    BONE_MASS = "bone_mass"
    BODY_WATER = "body_water"
    EXTRACELLULAR_WATER = "extracellular_water"
    INTRACELLULAR_WATER = "intracellular_water"
    VISCERAL_FAT = "visceral_fat"
    BASAL_METABOLIC_RATE = "basal_metabolic_rate"
    METABOLIC_AGE = "metabolic_age"
    SYSTOLIC_PRESSURE = "systolic_pressure"
    DIASTOLIC_PRESSURE = "diastolic_pressure"
    PULSE = "pulse"
    PULSE_WAVE_VELOCITY = "pulse_wave_velocity"
    VASCULAR_AGE = "vascular_age"
    NERVE_HEALTH_SCORE = "nerve_health_score"
    NERVE_RESPONSE_SCORE = "nerve_response_score"
    SKIN_CONDUCTANCE = "skin_conductance"
    BODY_TEMPERATURE = "body_temperature"
    SKIN_TEMPERATURE = "skin_temperature"
    READINESS_SCORE = "readiness_score"
    ACTIVITY_SCORE = "activity_score"
    HRV = "hrv"
    SLEEPING_HEART_RATE = "sleeping_heart_rate"
    SLEEP_EFFICIENCY = "sleep_efficiency"
    SLEEP_LATENCY = "sleep_latency"
    TEMPERATURE_DEVIATION = "temperature_deviation"
    STRESS_MINUTES = "stress_minutes"
    RECOVERY_MINUTES = "recovery_minutes"
    VO2_MAX = "vo2_max"
    BREATHING_DISTURBANCE = "breathing_disturbance"


METRIC_BOUNDS: dict[Metric, tuple[float, float]] = {
    Metric.RESTING_HEART_RATE: (20, 250),
    Metric.SLEEP_HOURS: (0, 24),
    Metric.DEEP_SLEEP_HOURS: (0, 24),
    Metric.REM_SLEEP_HOURS: (0, 24),
    Metric.AWAKE_MINUTES: (0, 1440),
    Metric.SLEEP_SCORE: (0, 100),
    Metric.STEPS: (0, 200_000),
    Metric.ACTIVE_CALORIES: (0, 50_000),
    Metric.INTENSITY_MINUTES: (0, 1440),
    Metric.STRESS: (0, 100),
    Metric.BODY_BATTERY: (0, 100),
    Metric.RESPIRATION: (1, 100),
    Metric.SPO2: (1, 100),
    Metric.WEIGHT: (1, 500),
    Metric.HEIGHT: (30, 280),
    Metric.FAT_RATIO: (1, 90),
    Metric.FAT_MASS: (0.1, 400),
    Metric.FAT_FREE_MASS: (1, 400),
    Metric.MUSCLE_MASS: (1, 300),
    Metric.BONE_MASS: (0.1, 50),
    Metric.BODY_WATER: (1, 300),
    Metric.EXTRACELLULAR_WATER: (0.1, 200),
    Metric.INTRACELLULAR_WATER: (0.1, 200),
    Metric.VISCERAL_FAT: (0, 100),
    Metric.BASAL_METABOLIC_RATE: (200, 10_000),
    Metric.METABOLIC_AGE: (1, 150),
    Metric.SYSTOLIC_PRESSURE: (30, 350),
    Metric.DIASTOLIC_PRESSURE: (10, 250),
    Metric.PULSE: (20, 300),
    Metric.PULSE_WAVE_VELOCITY: (1, 50),
    Metric.VASCULAR_AGE: (1, 150),
    Metric.NERVE_HEALTH_SCORE: (0, 200),
    Metric.NERVE_RESPONSE_SCORE: (0, 200),
    Metric.SKIN_CONDUCTANCE: (0, 500),
    Metric.BODY_TEMPERATURE: (33, 45),
    Metric.SKIN_TEMPERATURE: (20, 45),
    Metric.READINESS_SCORE: (0, 100),
    Metric.ACTIVITY_SCORE: (0, 100),
    Metric.HRV: (1, 500),
    Metric.SLEEPING_HEART_RATE: (20, 250),
    Metric.SLEEP_EFFICIENCY: (0, 100),
    Metric.SLEEP_LATENCY: (0, 1440),
    Metric.TEMPERATURE_DEVIATION: (-10, 10),
    Metric.STRESS_MINUTES: (0, 1440),
    Metric.RECOVERY_MINUTES: (0, 1440),
    Metric.VO2_MAX: (1, 100),
    Metric.BREATHING_DISTURBANCE: (0, 100),
}
METRIC_UNITS: dict[Metric, str] = {
    Metric.RESTING_HEART_RATE: "bpm",
    Metric.SLEEP_HOURS: "h",
    Metric.DEEP_SLEEP_HOURS: "h",
    Metric.REM_SLEEP_HOURS: "h",
    Metric.AWAKE_MINUTES: "min",
    Metric.SLEEP_SCORE: "/100",
    Metric.STEPS: "steps",
    Metric.ACTIVE_CALORIES: "kcal",
    Metric.INTENSITY_MINUTES: "min",
    Metric.STRESS: "/100",
    Metric.BODY_BATTERY: "/100",
    Metric.RESPIRATION: "/min",
    Metric.SPO2: "%",
    Metric.WEIGHT: "kg",
    Metric.HEIGHT: "cm",
    Metric.FAT_RATIO: "%",
    Metric.FAT_MASS: "kg",
    Metric.FAT_FREE_MASS: "kg",
    Metric.MUSCLE_MASS: "kg",
    Metric.BONE_MASS: "kg",
    Metric.BODY_WATER: "kg",
    Metric.EXTRACELLULAR_WATER: "kg",
    Metric.INTRACELLULAR_WATER: "kg",
    Metric.VISCERAL_FAT: "points",
    Metric.BASAL_METABOLIC_RATE: "kcal",
    Metric.METABOLIC_AGE: "years",
    Metric.SYSTOLIC_PRESSURE: "mmHg",
    Metric.DIASTOLIC_PRESSURE: "mmHg",
    Metric.PULSE: "bpm",
    Metric.PULSE_WAVE_VELOCITY: "m/s",
    Metric.VASCULAR_AGE: "years",
    Metric.NERVE_HEALTH_SCORE: "points",
    Metric.NERVE_RESPONSE_SCORE: "points",
    Metric.SKIN_CONDUCTANCE: "µS",
    Metric.BODY_TEMPERATURE: "°C",
    Metric.SKIN_TEMPERATURE: "°C",
    Metric.READINESS_SCORE: "/100",
    Metric.ACTIVITY_SCORE: "/100",
    Metric.HRV: "ms",
    Metric.SLEEPING_HEART_RATE: "bpm",
    Metric.SLEEP_EFFICIENCY: "%",
    Metric.SLEEP_LATENCY: "min",
    Metric.TEMPERATURE_DEVIATION: "°C",
    Metric.STRESS_MINUTES: "min",
    Metric.RECOVERY_MINUTES: "min",
    Metric.VO2_MAX: "ml/kg/min",
    Metric.BREATHING_DISTURBANCE: "points",
}


DAY_TOTALS = {
    Metric.STEPS,
    Metric.ACTIVE_CALORIES,
    Metric.INTENSITY_MINUTES,
    Metric.ACTIVITY_SCORE,
    Metric.STRESS_MINUTES,
    Metric.RECOVERY_MINUTES,
}
"""Metrics that grow all day long: only comparable once the day is over."""


class Sport(StrEnum):
    RUNNING = "running"
    WALKING = "walking"
    HIKING = "hiking"
    CYCLING = "cycling"
    SWIMMING = "swimming"
    OPEN_WATER_SWIMMING = "open_water_swimming"
    STRENGTH = "strength"
    YOGA = "yoga"
    PILATES = "pilates"
    CARDIO = "cardio"
    ROWING = "rowing"
    CLIMBING = "climbing"
    WINTER_SPORTS = "winter_sports"
    RACKET_SPORTS = "racket_sports"
    TEAM_SPORTS = "team_sports"
    MARTIAL_ARTS = "martial_arts"
    GOLF = "golf"
    BREATHWORK = "breathwork"
    MULTISPORT = "multisport"
    OTHER = "other"


Mood = Literal["bad", "worse", "same", "good", "great"]
"""How the user felt after a session, from the source."""
StressLevel = Literal["restored", "normal", "stressful"]
ResilienceLevel = Literal["limited", "adequate", "solid", "strong", "exceptional"]
BedtimeAdvice = Literal[
    "improve_efficiency",
    "earlier_bedtime",
    "later_bedtime",
    "earlier_wake_up_time",
    "later_wake_up_time",
    "follow_optimal_bedtime",
]
BiologicalSex = Literal["male", "female"]

Vector = tuple[float, float, float]


@dataclass(frozen=True)
class BodyPin:
    """Exact spot the user pinned on the 3D body: a point on its surface and the
    direction the surface faces there. Model space: y up, the figure faces +z, so its
    left side is +x."""

    position: Vector
    normal: Vector

    def __post_init__(self) -> None:
        values = (*self.position, *self.normal)
        if len(values) != 6 or not all(isfinite(v) for v in values):
            raise InvalidInput("invalid_input")
        if any(abs(v) > PIN_RANGE for v in self.position):
            raise InvalidInput("invalid_input")
        if any(abs(v) > 1 for v in self.normal):
            raise InvalidInput("invalid_input")


# In every kind below, ``name`` may only be empty in records written before it existed
# and in analyses: ``check_entry`` refuses it on what a user writes.
#
# Links hold the ids of other records of the same twin: see ``LINK_KINDS``.


@dataclass(frozen=True, kw_only=True)
class Condition:
    name: str
    start_date: date
    end_date: date | None = None
    """None while it is ongoing."""
    description: str = ""
    zone: BodyZone | None = None
    """None when it is not about a part of the body."""
    pin: BodyPin | None = None
    kind: Literal["condition"] = "condition"

    def __post_init__(self) -> None:
        _check_text(self.name, self.description)
        _check_place(self.zone, self.pin)
        _check_period(self.start_date, self.end_date)


@dataclass(frozen=True, kw_only=True)
class Symptom:
    name: str
    date_time: datetime
    zone: BodyZone
    severity: int
    description: str = ""
    pin: BodyPin | None = None
    """Set when placed on the 3D body; the zone is then the closest one."""
    condition_ids: list[str] = field(default_factory=list)
    activity_ids: list[str] = field(default_factory=list)
    """Those it appeared in, or is related to."""
    kind: Literal["symptom"] = "symptom"

    def __post_init__(self) -> None:
        if not 0 <= self.severity <= MAX_SEVERITY:
            raise InvalidInput("invalid_input")
        _check_text(self.name, self.description)


@dataclass(frozen=True, kw_only=True)
class Note:
    name: str
    date_time: datetime
    description: str = ""
    zone: BodyZone | None = None
    """None when it is not about a part of the body."""
    pin: BodyPin | None = None
    condition_ids: list[str] = field(default_factory=list)
    activity_ids: list[str] = field(default_factory=list)
    medication_ids: list[str] = field(default_factory=list)
    food_supplement_ids: list[str] = field(default_factory=list)
    analysis_ids: list[str] = field(default_factory=list)
    """Analyses the note is about."""
    appointment_ids: list[str] = field(default_factory=list)
    symptom_ids: list[str] = field(default_factory=list)
    document_ids: list[str] = field(default_factory=list)
    investigation_ids: list[str] = field(default_factory=list)
    """Discussions with the health agent that the note sums up."""
    turn_id: str | None = None
    """Last turn summed up, in that discussion. Set on a note made from a discussion,
    and kept when the discussion is deleted."""
    kind: Literal["note"] = "note"

    def __post_init__(self) -> None:
        _check_text(self.name)
        if len(self.description) > MAX_NOTE:
            raise InvalidInput("text_too_long")
        _check_place(self.zone, self.pin)


@dataclass(frozen=True, kw_only=True)
class Measurement:
    """A single value typed by the user."""

    name: str
    date_time: datetime
    value: float
    unit: str
    metric: Metric | None = None
    """Set for known metrics, which have limits and a chart."""
    description: str = ""
    kind: Literal["measurement"] = "measurement"

    def __post_init__(self) -> None:
        _check_text(self.name, self.description)
        if not isfinite(self.value) or not 0 < len(self.unit) <= MAX_UNIT:
            raise InvalidInput("invalid_input")
        if self.metric is None:
            return
        low, high = METRIC_BOUNDS[self.metric]
        if not low <= self.value <= high:
            raise InvalidInput("invalid_measurement")


@dataclass(frozen=True, kw_only=True)
class MedicationIntake:
    """A medication with a snapshot of its reference data, so the history stays valid
    if the reference changes or a connector is replaced."""

    medication_id: str
    """Code in the reference, not a link. Source-prefixed, e.g. ``fr-bdpm:61504672``;
    ``manual`` if typed by the user."""
    name: str
    source: str
    start_date: date
    end_date: date | None = None
    """None while it is being taken."""
    country: str | None = None
    ingredients: list[str] = field(default_factory=list)
    posology: str = ""
    description: str = ""
    condition_ids: list[str] = field(default_factory=list)
    kind: Literal["medication"] = "medication"

    def __post_init__(self) -> None:
        # Names from a reference can be longer than those a user types.
        _check_text("", self.name, self.posology, self.description)
        _check_period(self.start_date, self.end_date)


@dataclass(frozen=True, kw_only=True)
class FoodSupplement:
    """Like a medication, with a snapshot of its reference data. The defaults are for
    those typed by the user, and for records written before these fields."""

    name: str
    start_date: date
    end_date: date | None = None
    """None while it is being taken."""
    supplement_id: str = "manual"
    """Code in the reference, not a link, e.g. ``fr-complalim:233736``."""
    source: str = "manual"
    country: str | None = None
    brand: str = ""
    ingredients: list[str] = field(default_factory=list)
    nutrients: list[str] = field(default_factory=list)
    """Vitamins and minerals, with their amount a day when the user gives it. Never
    locked, even with a source: the French one has no amounts."""
    posology: str = ""
    description: str = ""
    kind: Literal["food_supplement"] = "food_supplement"

    def __post_init__(self) -> None:
        _check_text(self.name, self.description)
        for text in (self.brand, self.posology, *self.ingredients, *self.nutrients):
            _check_text(text)
        if max(len(self.ingredients), len(self.nutrients)) > MAX_INGREDIENTS:
            raise InvalidInput("invalid_input")
        _check_period(self.start_date, self.end_date)


@dataclass(frozen=True, kw_only=True)
class Activity:
    """One session of sport or wellness, typed by the user or imported. An imported one
    has no name until the user gives it one: its sport and ``source_title`` are shown
    instead, so that the sport follows the language of the app."""

    name: str
    sport: Sport
    start_time: datetime
    end_time: datetime
    description: str = ""
    distance_m: float | None = None
    calories_kcal: float | None = None
    source: str | None = None
    """Tracker it was imported from. None if typed by the user."""
    source_ref: str | None = None
    """Keyed hash of its id there."""
    source_title: str = ""
    """Its title there, which often starts with a place."""
    source_url: str | None = None
    """Its page there, which can be public and name the user: only shown to them, and
    never given to the health agent nor put in an export."""
    # Below: only given by a source, which leaves out what it does not know.
    duration_s: float | None = None
    """Without the pauses."""
    average_speed_mps: float | None = None
    max_speed_mps: float | None = None
    elevation_gain_m: float | None = None
    average_heart_rate_bpm: int | None = None
    max_heart_rate_bpm: int | None = None
    heart_rate_zones_s: list[int] | None = None
    """Seconds in each of the five zones, from the easiest."""
    vo2_max: float | None = None
    aerobic_effect: float | None = None
    anaerobic_effect: float | None = None
    """Both from 0 to 5."""
    training_load: float | None = None
    moderate_minutes: int | None = None
    vigorous_minutes: int | None = None
    body_battery_change: int | None = None
    average_hrv_ms: int | None = None
    mood: Mood | None = None
    kind: Literal["activity"] = "activity"

    def __post_init__(self) -> None:
        _check_text(self.name, self.description)
        _check_text(self.source_title)
        _check_period(self.start_time, self.end_time)
        for value in (self.distance_m, self.calories_kcal):
            if value is not None and not (isfinite(value) and value >= 0):
                raise InvalidInput("invalid_input")

    def with_texts_of(self, other: "Activity") -> "Activity":
        """On an imported activity, the texts belong to the user and the rest to the
        source."""
        return replace(self, name=other.name, description=other.description)


class AppointmentCategory(StrEnum):
    """What an appointment is about."""

    DOCTOR = "doctor"
    PHYSIOTHERAPIST = "physiotherapist"
    OSTEOPATH = "osteopath"
    OPHTHALMOLOGIST = "ophthalmologist"
    DENTIST = "dentist"
    DERMATOLOGIST = "dermatologist"
    GYNECOLOGIST = "gynecologist"
    CARDIOLOGIST = "cardiologist"
    MENTAL_HEALTH = "mental_health"
    SPECIALIST = "specialist"
    BLOOD_TEST = "blood_test"
    URINE_TEST = "urine_test"
    MRI = "mri"
    CT_SCAN = "ct_scan"
    X_RAY = "x_ray"
    ULTRASOUND = "ultrasound"
    IMAGING = "imaging"
    """Another imaging exam, or one whose type is not said."""
    ECG = "ecg"
    ENDOSCOPY = "endoscopy"
    BIOPSY = "biopsy"
    VACCINATION = "vaccination"
    HOSPITAL = "hospital"
    TRAVEL = "travel"
    OTHER = "other"


@dataclass(frozen=True, kw_only=True)
class Appointment:
    """A visit to a health professional or a medical test, past or upcoming, or a
    trip."""

    name: str
    date_time: datetime
    description: str = ""
    condition_ids: list[str] = field(default_factory=list)
    hidden: bool = False
    """Left out of the lists because the user finds it irrelevant."""
    all_day: bool = False
    """Only the day counts, the UTC one of ``date_time``."""
    category: AppointmentCategory | None = None
    category_edited: bool = False
    """The user corrected the category of an import: the next ones keep it."""
    source: str | None = None
    """Calendar it was imported from. None if typed by the user."""
    source_ref: str | None = None
    """Id of the event in that calendar."""
    location: str = ""
    """Where it takes place, as written in the calendar."""
    kind: Literal["appointment"] = "appointment"

    def __post_init__(self) -> None:
        _check_text(self.name, self.description)
        if len(self.location) > MAX_LOCATION:
            raise InvalidInput("text_too_long")


class DocumentType(StrEnum):
    """What a document can be once anonymised. The browser converts everything else."""

    JPEG = "image/jpeg"
    PNG = "image/png"
    PDF = "application/pdf"


@dataclass(frozen=True)
class DocumentText:
    """What was read in a document."""

    text: str
    partial: bool = False
    """Some pages could not be read."""


@dataclass(frozen=True, kw_only=True)
class Document:
    """Description of an anonymised document. Its content is in the file storage, as
    one series of bytes cut into parts of ``PART_BYTES``: the files one after the
    other."""

    name: str
    mime_type: DocumentType
    sizes: list[int]
    """Bytes of each file. Several files are an image sequence."""
    file_id: str
    """Random name of the content in the file storage. Kept in here only, so that the
    storage alone does not tell which files belong together to someone."""
    description: str = ""
    appointment_ids: list[str] = field(default_factory=list)
    condition_ids: list[str] = field(default_factory=list)
    ready: bool = False
    """The whole content was received."""
    text: str | None = None
    """What is written in the pictures, to search them. None: not read yet."""
    text_partial: bool = False
    indexed_with: str = ""
    """Embedding model of the chunks of the text. Empty: not indexed."""
    kind: Literal["document"] = "document"

    def __post_init__(self) -> None:
        _check_text(self.name, self.description)
        images = self.mime_type in {DocumentType.JPEG, DocumentType.PNG}
        if not 1 <= len(self.sizes) <= (MAX_SEQUENCE if images else 1):
            raise InvalidInput("invalid_input")
        if min(self.sizes) < 1:
            raise InvalidInput("invalid_input")
        if self.size > MAX_DOCUMENT_BYTES:
            raise InvalidInput("document_too_large")

    @property
    def size(self) -> int:
        return sum(self.sizes)

    @property
    def part_count(self) -> int:
        return -(-self.size // PART_BYTES)

    def part_size(self, number: int) -> int:
        """Bytes of a part: all are full but the last one."""
        if not 0 <= number < self.part_count:
            raise NotFound("not_found")
        return min(PART_BYTES, self.size - number * PART_BYTES)


@dataclass(frozen=True)
class Finding:
    title: str
    explanation: str
    uncertainty: str
    evidence: list[str] = field(default_factory=list)
    """Ids of the records this finding relies on."""


@dataclass(frozen=True, kw_only=True)
class Analysis:
    """What the health agent answered. Assistive information, never a diagnosis."""

    name: str
    date_time: datetime
    description: str
    """Summary of the answer."""
    findings: list[Finding]
    questions: list[str]
    urgent: bool
    urgent_reason: str
    model: str
    is_sample: bool
    # The records the findings rely on, by kind.
    condition_id: str | None = None
    symptom_ids: list[str] = field(default_factory=list)
    measurement_ids: list[str] = field(default_factory=list)
    appointment_ids: list[str] = field(default_factory=list)
    """Only in old analyses, which could use medical tests."""
    medication_ids: list[str] = field(default_factory=list)
    food_supplement_ids: list[str] = field(default_factory=list)
    note_ids: list[str] = field(default_factory=list)
    activity_ids: list[str] = field(default_factory=list)
    kind: Literal["analysis"] = "analysis"


@dataclass(frozen=True, kw_only=True)
class Investigation:
    """A discussion with the health agent about an entry, as the user
    sees it. What the agent needs to go on is kept apart, under the same id."""

    name: str
    """That of the entry when it started."""
    about: Literal["symptom", "condition", "appointment"]
    date_time: datetime
    symptom_ids: list[str]
    condition_ids: list[str]
    model: str
    turns: list[Turn]
    """In the order they were asked."""
    appointment_ids: list[str] = field(default_factory=list)
    """One id in one of the three lists, or none once this entry is deleted."""
    kind: Literal["investigation"] = "investigation"


# ------------------------------------------------- daily summaries (trackers)
#
# Our names and units, not those of a source. A value the source does not give is None,
# never zero.


@dataclass(frozen=True, kw_only=True)
class DailySteps:
    count: int | None = None
    distance_m: float | None = None


@dataclass(frozen=True, kw_only=True)
class DailyFloors:
    ascended: int | None = None
    descended: int | None = None


@dataclass(frozen=True, kw_only=True)
class DailyCalories:
    resting_kcal: int | None = None
    active_kcal: int | None = None


@dataclass(frozen=True, kw_only=True)
class DailyHeartRate:
    """The resting value can be below the minimum: sources compute them differently."""

    min_bpm: int | None = None
    max_bpm: int | None = None
    resting_bpm: int | None = None


@dataclass(frozen=True, kw_only=True)
class DailyIntensityMinutes:
    moderate: int | None = None
    vigorous: int | None = None


@dataclass(frozen=True, kw_only=True)
class DailyStress:
    average: int | None = None
    max: int | None = None
    high_s: int | None = None
    recovery_s: int | None = None
    """Time spent in high stress and in high recovery, for a source without levels."""
    level: StressLevel | None = None


@dataclass(frozen=True, kw_only=True)
class DailyBodyBattery:
    min: int | None = None
    max: int | None = None
    charged: int | None = None
    drained: int | None = None


@dataclass(frozen=True, kw_only=True)
class DailyRespiration:
    """Breaths per minute."""

    average: int | None = None
    min: int | None = None
    max: int | None = None


@dataclass(frozen=True, kw_only=True)
class DailySpo2:
    average_pct: int | None = None
    min_pct: int | None = None
    breathing_disturbance_index: int | None = None
    """From 0 to 100."""


@dataclass(frozen=True, kw_only=True)
class DailySleep:
    """The night that ended on that day."""

    start_time: datetime | None = None
    end_time: datetime | None = None
    duration_s: int | None = None
    """Asleep: without the time awake, nor the naps."""
    deep_s: int | None = None
    light_s: int | None = None
    rem_s: int | None = None
    awake_s: int | None = None
    awake_count: int | None = None
    nap_s: int | None = None
    score: int | None = None
    """From 0 to 100."""
    efficiency_pct: int | None = None
    latency_s: int | None = None
    """Time taken to fall asleep."""
    average_heart_rate_bpm: int | None = None
    average_hrv_ms: int | None = None
    restless_periods: int | None = None


@dataclass(frozen=True, kw_only=True)
class DailyWeight:
    """Last weighing of the day."""

    weight_kg: float | None = None


@dataclass(frozen=True, kw_only=True)
class DailyBedtime:
    """When the source advises to go to bed, in seconds from midnight, local time. A
    negative one is before midnight."""

    advice: BedtimeAdvice | None = None
    earliest_s: int | None = None
    latest_s: int | None = None


@dataclass(frozen=True, kw_only=True)
class DailyReadiness:
    """How well the body has recovered."""

    score: int | None = None
    temperature_deviation_c: float | None = None
    """Difference with the usual temperature of the person."""
    temperature_trend_c: float | None = None


@dataclass(frozen=True, kw_only=True)
class DailyResilience:
    """How well the body copes with stress over the last weeks."""

    level: ResilienceLevel | None = None


@dataclass(frozen=True, kw_only=True)
class DailyMovement:
    score: int | None = None
    sedentary_s: int | None = None


@dataclass(frozen=True, kw_only=True)
class DailyCardio:
    """Estimates of the source, not measurements of a medical device."""

    vo2_max: float | None = None
    vascular_age: int | None = None
    pulse_wave_velocity_mps: float | None = None


@dataclass(frozen=True, kw_only=True)
class DailyProfile:
    """What the user declared to the source, as it was on that day. Never a metric: a
    weight typed long ago is not a weighing."""

    age: int | None = None
    height_cm: float | None = None
    weight_kg: float | None = None
    biological_sex: BiologicalSex | None = None


@dataclass(frozen=True, kw_only=True)
class DailyTag:
    """What the user noted in the source, such as a coffee or a headache."""

    name: str
    """Their own words or, if ``code`` is set, empty."""
    code: str = ""
    """Of the source, for one of its tags."""
    comment: str = ""
    start_time: datetime | None = None
    end_time: datetime | None = None


@dataclass(frozen=True, kw_only=True)
class DailySummary:
    """One day of tracker data. One record per date and source."""

    date: date
    """The user's local day, as given by the source."""
    source: str
    steps: DailySteps | None = None
    floors: DailyFloors | None = None
    calories: DailyCalories | None = None
    heart_rate: DailyHeartRate | None = None
    intensity_minutes: DailyIntensityMinutes | None = None
    stress: DailyStress | None = None
    body_battery: DailyBodyBattery | None = None
    respiration: DailyRespiration | None = None
    spo2: DailySpo2 | None = None
    sleep: DailySleep | None = None
    weight: DailyWeight | None = None
    bedtime: DailyBedtime | None = None
    readiness: DailyReadiness | None = None
    resilience: DailyResilience | None = None
    movement: DailyMovement | None = None
    cardio: DailyCardio | None = None
    profile: DailyProfile | None = None
    tags: list[DailyTag] = field(default_factory=list)
    rest_mode: bool = False
    """The user told the source that they were ill or needed rest."""
    person_ref: str | None = None
    """Same as in ``Reading``. None from a source connected with a key."""
    kind: Literal["daily_summary"] = "daily_summary"

    @property
    def metrics(self) -> dict[Metric, float]:
        """The values of the day that have a chart."""
        minutes = self.intensity_minutes
        battery = self.body_battery
        breaths = self.respiration
        sleep = self.sleep or DailySleep()
        stress = self.stress or DailyStress()
        readiness = self.readiness or DailyReadiness()
        cardio = self.cardio or DailyCardio()
        values: dict[Metric, float | None] = {
            Metric.STEPS: self.steps.count if self.steps else None,
            Metric.RESTING_HEART_RATE: self.heart_rate.resting_bpm
            if self.heart_rate
            else None,
            Metric.ACTIVE_CALORIES: self.calories.active_kcal
            if self.calories
            else None,
            Metric.INTENSITY_MINUTES: (minutes.moderate or 0) + (minutes.vigorous or 0)
            if minutes
            else None,
            Metric.STRESS: stress.average,
            Metric.STRESS_MINUTES: _divided(stress.high_s, 60),
            Metric.RECOVERY_MINUTES: _divided(stress.recovery_s, 60),
            Metric.BODY_BATTERY: battery.max if battery else None,
            Metric.RESPIRATION: breaths.average if breaths else None,
            Metric.SPO2: self.spo2.average_pct if self.spo2 else None,
            Metric.BREATHING_DISTURBANCE: self.spo2.breathing_disturbance_index
            if self.spo2
            else None,
            Metric.SLEEP_HOURS: _divided(sleep.duration_s, 3600),
            Metric.DEEP_SLEEP_HOURS: _divided(sleep.deep_s, 3600),
            Metric.REM_SLEEP_HOURS: _divided(sleep.rem_s, 3600),
            Metric.AWAKE_MINUTES: _divided(sleep.awake_s, 60),
            Metric.SLEEP_SCORE: sleep.score,
            Metric.SLEEP_EFFICIENCY: sleep.efficiency_pct,
            Metric.SLEEP_LATENCY: _divided(sleep.latency_s, 60),
            Metric.SLEEPING_HEART_RATE: sleep.average_heart_rate_bpm,
            Metric.HRV: sleep.average_hrv_ms,
            Metric.WEIGHT: self.weight.weight_kg if self.weight else None,
            Metric.READINESS_SCORE: readiness.score,
            Metric.TEMPERATURE_DEVIATION: readiness.temperature_deviation_c,
            Metric.ACTIVITY_SCORE: self.movement.score if self.movement else None,
            Metric.VO2_MAX: cardio.vo2_max,
            Metric.VASCULAR_AGE: cardio.vascular_age,
            Metric.PULSE_WAVE_VELOCITY: cardio.pulse_wave_velocity_mps,
        }
        return {metric: v for metric, v in values.items() if v is not None}


def _divided(seconds: int | None, unit: int) -> float | None:
    return None if seconds is None else round(seconds / unit, 2)


@dataclass(frozen=True, kw_only=True)
class Reading:
    """What a device of the user measured at once: a weighing with the body composition,
    a blood pressure, a temperature... One record per measurement."""

    source: str
    source_ref: str
    """Keyed hash of the id in the source."""
    person_ref: str
    """Keyed hash of the person in the source: an account there can have several, and
    two people must never end up in one twin."""
    date_time: datetime
    day: date
    """The user's local day, compared with the days of the other sources."""
    values: dict[Metric, float]
    """In the units of ``METRIC_UNITS``."""
    kind: Literal["reading"] = "reading"


UserEntry = (
    Condition
    | Symptom
    | Note
    | Measurement
    | MedicationIntake
    | FoodSupplement
    | Activity
    | Appointment
)
"""What a user can write. Analyses and investigations are written by the agent
only, daily summaries and readings by imports only, and documents with their content."""

RecordData = UserEntry | Document | Analysis | Investigation | DailySummary | Reading

AGENT = "agent"
"""Author of analyses and investigations. Imported records have their source as author,
and everything else the owner's twin id."""


@dataclass(frozen=True, kw_only=True)
class HealthRecord:
    id: str
    data: RecordData
    created_by: str
    updated_by: str
    created_at: datetime | None = None
    """None in records written before dates were kept."""
    updated_at: datetime | None = None

    @property
    def moment(self) -> datetime:
        """When it happened or started: the place of the record in the timeline."""
        data = self.data
        if isinstance(data, Condition | MedicationIntake | FoodSupplement):
            return datetime.combine(data.start_date, time.min, UTC)
        if isinstance(data, DailySummary):
            return datetime.combine(data.date, time.min, UTC)
        if isinstance(data, Document):  # when it was added
            return self.created_at or datetime.min.replace(tzinfo=UTC)
        return data.start_time if isinstance(data, Activity) else data.date_time

    @property
    def day(self) -> date | None:
        """The day, when it has no time: it is then the same in every time zone."""
        data = self.data
        day_only = isinstance(
            data, Condition | MedicationIntake | FoodSupplement | DailySummary
        ) or (isinstance(data, Appointment) and data.all_day)
        return self.moment.date() if day_only else None

    def is_between(self, start: datetime | None, end: datetime | None) -> bool:
        """Whether it happened or started from ``start`` to ``end``, both included.
        A day without a time is compared with the days of the bounds as the user sees
        them: their offset is the one of the user's time zone."""
        day = self.day
        if day is not None:
            return (start is None or day >= start.date()) and (
                end is None or day <= end.date()
            )
        return (start is None or self.moment >= start) and (
            end is None or self.moment <= end
        )

    def is_named(self, words: str) -> bool:
        """Whether the name has all these words, or parts of words. Case and accents
        do not count. For a document, the words written in it count too, and for an
        activity, those of its title in the source."""
        name = getattr(self.data, "name", "")
        if isinstance(self.data, Activity):
            name = f"{name}\n{self.data.source_title}"
        if isinstance(self.data, Document) and self.data.text:
            name = f"{name}\n{self.data.text}"
        name = fold(name)
        return all(word in name for word in fold(words).split())

    @property
    def is_imported(self) -> bool:
        """Whether it comes from a connector: its source has the last word."""
        data = self.data
        return isinstance(data, DailySummary | Reading) or (
            isinstance(data, Activity | Appointment) and data.source is not None
        )

    def concerns(self, since: datetime) -> bool:
        """Whether it happened after ``since``, or was still going on then."""
        data = self.data
        if isinstance(data, Condition | MedicationIntake | FoodSupplement):
            return data.end_date is None or data.end_date >= since.date()
        return self.moment >= since


# ---------------------------------------------------------------- links


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def redact_identity(
    text: str, name: str, email: str | None, birth_date: date | None
) -> str:
    """Text without email addresses, the words of the user's name nor their birth date:
    what was left visible in a picture must not be copied next to health data."""
    hidden = "[…]"
    text = _EMAIL.sub(hidden, text)
    words = [re.escape(word) for word in re.findall(r"\w{2,}", name)]
    if email:
        words.append(re.escape(email))
    if birth_date:
        day, month, year = birth_date.day, birth_date.month, birth_date.year
        words.append(rf"0?{day}[/.\- ]0?{month}[/.\- ](?:{year}|{year % 100:02})")
        words.append(rf"{year}-{month:02}-{day:02}")
    if words:
        text = re.sub(rf"\b(?:{'|'.join(words)})\b", hidden, text, flags=re.IGNORECASE)
    return text


def fold(text: str) -> str:
    """Lower case without accents: "echographie" finds "Échographie"."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


LINK_KINDS = {
    "condition_id": "condition",
    "condition_ids": "condition",
    "symptom_ids": "symptom",
    "note_ids": "note",
    "measurement_ids": "measurement",
    "medication_ids": "medication",
    "food_supplement_ids": "food_supplement",
    "activity_ids": "activity",
    "appointment_ids": "appointment",
    "analysis_ids": "analysis",
    "document_ids": "document",
    "investigation_ids": "investigation",
}
"""Fields that hold links, and the kind of record each one must point to."""


def links(data: RecordData) -> set[tuple[str, str]]:
    """Every link of a record, as (id, expected kind)."""
    found: set[tuple[str, str]] = set()
    for name, kind in LINK_KINDS.items():
        value = getattr(data, name, None)
        ids = [value] if isinstance(value, str) else value or []
        found.update((link, kind) for link in ids)
    return found


def map_links[Data: RecordData](
    data: Data, convert: Callable[[str], str | None]
) -> Data:
    """Replace each link by ``convert(link)``, or remove it if that is None."""
    changes: dict[str, Any] = {}
    for name in LINK_KINDS:
        value = getattr(data, name, None)
        if isinstance(value, str):
            changes[name] = convert(value)
        elif value:
            converted = (convert(link) for link in value)
            changes[name] = [link for link in converted if link is not None]
    return replace(data, **changes)


def without_links_to(
    ids: set[str], records: list[HealthRecord], now: datetime, author: str
) -> list[HealthRecord]:
    """The records that refer to one of ``ids``, without these links."""
    return [
        replace(
            record,
            data=map_links(record.data, lambda link: None if link in ids else link),
            updated_at=now,
            updated_by=author,
        )
        for record in records
        if record.id not in ids and ids & {link for link, _ in links(record.data)}
    ]


# ---------------------------------------------------------------- rules


def check_entry(data: UserEntry | Document, now: datetime) -> None:
    """Rules for what a user writes: a name, except for an imported activity, and no
    date in the future except for appointments and planned ends."""
    imported = isinstance(data, Activity) and data.source is not None
    if not data.name.strip() and not imported:
        raise InvalidInput("empty_name")
    if isinstance(data, Document):
        return
    if isinstance(data, Condition | MedicationIntake | FoodSupplement):
        # The user's day can be one ahead of the UTC one.
        if data.start_date > now.date() + timedelta(days=1):
            raise InvalidInput("future_date")
        return
    moment = data.end_time if isinstance(data, Activity) else data.date_time
    if moment.tzinfo is None:
        raise InvalidInput("invalid_input")
    if not isinstance(data, Appointment) and moment > now + _CLOCK_SKEW:
        raise InvalidInput("future_date")


def _check_text(name: str, *texts: str) -> None:
    if len(name) > MAX_NAME or any(len(text) > MAX_TEXT for text in texts):
        raise InvalidInput("text_too_long")


def _check_place(zone: BodyZone | None, pin: BodyPin | None) -> None:
    """A pin always comes with the zone it stands on."""
    if pin is not None and zone is None:
        raise InvalidInput("invalid_input")


def _check_period[Moment: (date, datetime)](start: Moment, end: Moment | None) -> None:
    if end is not None and end < start:
        raise InvalidInput("end_before_start")
