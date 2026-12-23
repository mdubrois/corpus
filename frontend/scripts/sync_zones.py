"""Write what depends on the list of zones in body_zones.py: the backend enum, the
frontend lists (src/features/body/zones.ts) and the zone names in both locale files.

    python3 frontend/scripts/sync_zones.py

Run it after changing body_zones.py, then export the meshes (export_body.py), regenerate
the OpenAPI schema and the TypeScript types (see AGENTS.md).
"""

# system imports
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# local imports
import body_zones as zones  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def backend_enum() -> None:
    path = ROOT / "backend/app/domain/records.py"
    text = path.read_text()
    start = text.index("class BodyZone(StrEnum):")
    end = text.index("class Metric(StrEnum):")
    members = "".join(f'    {zone.upper()} = "{zone}"\n' for zone in [*zones.IDS, *zones.LEGACY])
    head = (
        "class BodyZone(StrEnum):\n"
        '    """Zones of the body view. Values are English anatomical terms, after the surface\n'
        "    anatomy of the Terminologia Anatomica; the right side is the person's right. The\n"
        '    last ones are older names, kept so that saved entries stay valid."""\n\n'
    )
    path.write_text(text[:start] + head + members + "\n\n" + text[end:])


def frontend_lists() -> None:
    lines = [
        "import type { Zone } from '../../shared/api/types';",
        "",
        "export type Side = 'front' | 'back';",
        "export type Figure = 'female' | 'male';",
        "",
        "/** Every zone that can be pinned, by part of the body, for the lists. Written by",
        " * scripts/sync_zones.py from scripts/body_zones.py: do not edit by hand. */",
        "export const zoneGroups = {",
    ]
    for key in zones.GROUPS:
        ids = [z.id for z in zones.ZONES if z.group == key]
        lines.append(f"  {key}: [{', '.join(repr(i) for i in ids)}],")
    lines += [
        "} satisfies Record<string, Zone[]>;",
        "",
        "export const zones: Zone[] = Object.values(zoneGroups).flat();",
        "",
        "/** Names used before the finer zones existed, and the zone each one shows as. */",
        "export const legacyZones: Partial<Record<Zone, Zone>> = {",
    ]
    lines += [f"  {old}: '{new}'," for old, new in zones.LEGACY.items()]
    lines += [
        "};",
        "",
        "/** The zone of the current list that stands for this one. */",
        "export const currentZone = (zone: Zone): Zone => legacyZones[zone] ?? zone;",
        "",
    ]
    (ROOT / "frontend/src/features/body/zones.ts").write_text("\n".join(lines))


def locales() -> None:
    for index, lang in enumerate(("en", "fr")):
        path = ROOT / f"frontend/src/shared/i18n/locales/{lang}/common.json"
        data = json.loads(path.read_text())
        names = {z.id: (z.en, z.fr)[index] for z in zones.ZONES}
        names.update({old: zones.LEGACY_LABELS[old][index] for old in zones.LEGACY})
        groups = {key: labels[index] for key, labels in zones.GROUPS.items()}
        data["zones"] = names
        data["zoneGroups"] = groups
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    backend_enum()
    frontend_lists()
    locales()
    print(f"{len(zones.IDS)} zones, {len(zones.LEGACY)} older names")
