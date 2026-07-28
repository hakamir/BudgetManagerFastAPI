"""
Keep the icon catalogue and the frontend registry in sync with the installed
Lucide package.

    python scripts/icons.py check   # validate every key against @lucide/vue
    python scripts/icons.py gen     # (re)write frontend/src/icons/registry.ts

app/seeds/icons_seed.py::ICONS is the source of truth. The registry is derived
from it, never edited by hand, so a key can never exist on one side only.

The authoritative kebab -> PascalCase mapping is read out of the installed
package's type declarations rather than guessed, which means `check` is tied to
the exact Lucide version in frontend/node_modules.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.seeds.categories_seed import referenced_icons  # noqa: E402
from app.seeds.icons_seed import ICONS  # noqa: E402

DECLARATIONS = ROOT / "frontend" / "node_modules" / "@lucide" / "vue" / "dist" / "lucide-vue.d.ts"
REGISTRY = ROOT / "frontend" / "src" / "icons" / "registry.ts"

DOC_BLOCK_RE = re.compile(r"/\*\*(.*?)\*/", re.DOTALL)
NAME_RE = re.compile(r"@name\s+(\w+)")
KEY_RE = re.compile(r"lucide\.dev/icons/([a-z0-9-]+)")


def lucide_components() -> dict[str, str]:
    """Map every published Lucide key to its Vue component name."""

    if not DECLARATIONS.exists():
        sys.exit(
            f"{DECLARATIONS} not found.\n"
            f"Run `npm install` in frontend/ first -- the installed package is "
            f"what defines the valid icon names."
        )

    source = DECLARATIONS.read_text(encoding="utf-8")

    components: dict[str, str] = {}
    for block in DOC_BLOCK_RE.findall(source):
        name = NAME_RE.search(block)
        key = KEY_RE.search(block)

        if name and key:
            components[key.group(1)] = name.group(1)

    if not components:
        sys.exit(f"Could not parse any icon out of {DECLARATIONS} -- format changed?")

    return components


def check() -> int:
    components = lucide_components()
    print(f"{len(components)} icons available in the installed @lucide/vue.")

    failed = False

    unknown = [key for key in ICONS if key not in components]
    if unknown:
        failed = True
        print(f"\n{len(unknown)} key(s) in ICONS do not exist in Lucide:")
        for key in unknown:
            print(f"  - {key}    https://lucide.dev/icons/?search={key}")

    duplicates = sorted({key for key in ICONS if ICONS.count(key) > 1})
    if duplicates:
        failed = True
        print(f"\nDuplicate key(s) in ICONS: {duplicates}")

    uncatalogued = sorted(referenced_icons() - set(ICONS))
    if uncatalogued:
        failed = True
        print(f"\nKey(s) used by GROUPS but missing from ICONS: {uncatalogued}")

    if failed:
        return 1

    unused = sorted(set(ICONS) - referenced_icons())
    print(f"{len(ICONS)} catalogued keys, all valid.")
    if unused:
        print(f"{len(unused)} catalogued but unused by any system category: {unused}")

    return 0


def gen() -> int:
    components = lucide_components()

    unknown = [key for key in ICONS if key not in components]
    if unknown:
        sys.exit(f"Refusing to generate: unknown key(s) {unknown}. Run `check` first.")

    pairs = sorted((key, components[key]) for key in set(ICONS))

    imports = ",\n".join(f"  {component}" for _, component in pairs)
    entries = "\n".join(f"  '{key}': {component}," for key, component in pairs)

    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(
        f"""// AUTO-GENERATED -- do not edit by hand.
// Source of truth: app/seeds/icons_seed.py
// Regenerate with: python scripts/icons.py gen
import {{
{imports},
}} from '@lucide/vue'
import type {{ LucideIcon }} from '@lucide/vue'

/**
 * Maps the Lucide key stored in Icon.src to its Vue component.
 *
 * Listing the components explicitly (rather than resolving them dynamically)
 * is what keeps tree-shaking working: only these {len(pairs)} icons end up in the
 * bundle instead of all {len(components)} of them.
 */
export const ICON_REGISTRY = {{
{entries}
}} satisfies Record<string, LucideIcon>

export type IconKey = keyof typeof ICON_REGISTRY
""",
        encoding="utf-8",
    )

    print(f"Wrote {len(pairs)} icons to {REGISTRY.relative_to(ROOT)}.")
    return 0


COMMANDS = {"check": check, "gen": gen}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        sys.exit(f"usage: python scripts/icons.py {{{'|'.join(COMMANDS)}}}")

    sys.exit(COMMANDS[sys.argv[1]]())
