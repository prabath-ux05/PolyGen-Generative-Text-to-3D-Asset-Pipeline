"""Deterministic structured prompt interpretation for procedural 3D generation.

NOTE: This module uses explicit rule-based natural-language parsing (regex,
phrase tables, synonym maps, and clause weighting). It is NOT an LLM and does
not invoke any neural network or external inference service.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any


SUPPORTED_CATEGORIES_SUMMARY = (
    "car (sports car, hypercar, supercar, electric car, race car, sedan, SUV, truck, rover), "
    "table (dining table, coffee table, desk, round table), "
    "chair (office chair, armchair, dining chair, stool, throne, sofa), "
    "spaceship (fighter, shuttle, starship, spacecraft, cruiser, rocket), "
    "castle (fortress, citadel, tower, building, house, cottage, skyscraper), "
    "robot (humanoid, mech, android, cyborg, drone, bot), "
    "or explicit basic shapes (sphere/orb, pillar/column, torus/ring, cone/pyramid, crate)."
)


class UnsupportedPromptError(ValueError):
    """Raised when a prompt cannot be reliably mapped to a supported procedural category."""

    def __init__(self, prompt: str, reason: str | None = None):
        self.prompt = prompt
        base = (
            reason
            or "This prompt could not be matched to a supported procedural 3D model category."
        )
        super().__init__(
            f"{base} Supported categories: {SUPPORTED_CATEGORIES_SUMMARY} "
            "Please rephrase your prompt to describe one of these objects, or enable neural inference mode."
        )


@dataclass(frozen=True)
class ParsedPrompt:
    """Structured deterministic interpretation of a user prompt."""

    raw_prompt: str
    normalized_prompt: str
    category: str | None
    subtype: str | None
    components: tuple[str, ...]
    materials: tuple[str, ...]
    colors: tuple[str, ...]
    style: str
    geometric_features: tuple[str, ...]
    complexity: str
    confidence: float
    matched_terms: tuple[str, ...]

    @property
    def primary_color(self) -> str | None:
        return self.colors[0] if self.colors else None

    @property
    def secondary_color(self) -> str | None:
        return self.colors[1] if len(self.colors) > 1 else None

    @property
    def primary_material(self) -> str | None:
        return self.materials[0] if self.materials else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_prompt": self.raw_prompt,
            "normalized_prompt": self.normalized_prompt,
            "category": self.category,
            "subtype": self.subtype,
            "components": list(self.components),
            "materials": list(self.materials),
            "colors": list(self.colors),
            "style": self.style,
            "geometric_features": list(self.geometric_features),
            "complexity": self.complexity,
            "confidence": round(self.confidence, 3),
            "matched_terms": list(self.matched_terms),
            "parser_type": "deterministic_rule_based",
        }


# (category, term, weight) — longer multi-word phrases carry higher weight.
_CATEGORY_TERMS: tuple[tuple[str, str, float], ...] = (
    # Car & vehicles
    ("car", "formula 1 car", 4.0),
    ("car", "f1 car", 4.0),
    ("car", "sports car", 4.0),
    ("car", "sport car", 4.0),
    ("car", "electric hypercar", 4.5),
    ("car", "electric supercar", 4.5),
    ("car", "electric car", 4.0),
    ("car", "electric vehicle", 4.0),
    ("car", "race car", 4.0),
    ("car", "racing car", 4.0),
    ("car", "muscle car", 4.0),
    ("car", "concept car", 4.0),
    ("car", "pickup truck", 3.8),
    ("car", "hypercar", 3.8),
    ("car", "supercar", 3.8),
    ("car", "sportscar", 3.8),
    ("car", "racecar", 3.8),
    ("car", "automobile", 3.2),
    ("car", "convertible", 3.4),
    ("car", "hatchback", 3.3),
    ("car", "limousine", 3.3),
    ("car", "roadster", 3.5),
    ("car", "coupe", 3.3),
    ("car", "sedan", 3.2),
    ("car", "truck", 3.0),
    ("car", "buggy", 3.0),
    ("car", "rover", 3.0),
    ("car", "jeep", 3.0),
    ("car", "taxi", 3.0),
    ("car", "suv", 3.2),
    ("car", "van", 2.8),
    ("car", "bus", 2.8),
    ("car", "ev", 2.4),
    ("car", "vehicle", 2.5),
    ("car", "car", 3.0),
    # Table & desk
    ("table", "dining table", 4.0),
    ("table", "coffee table", 4.0),
    ("table", "conference table", 4.0),
    ("table", "office desk", 4.0),
    ("table", "writing desk", 4.0),
    ("table", "work table", 3.8),
    ("table", "side table", 3.8),
    ("table", "end table", 3.8),
    ("table", "round table", 4.0),
    ("table", "console table", 3.8),
    ("table", "workbench", 3.4),
    ("table", "workstation", 3.0),
    ("table", "nightstand", 3.2),
    ("table", "table", 3.0),
    ("table", "desk", 3.0),
    # Chair & seating
    ("chair", "office chair", 4.0),
    ("chair", "gaming chair", 4.0),
    ("chair", "dining chair", 4.0),
    ("chair", "swivel chair", 4.0),
    ("chair", "rocking chair", 4.0),
    ("chair", "accent chair", 3.8),
    ("chair", "lounge chair", 3.8),
    ("chair", "bar stool", 3.6),
    ("chair", "armchair", 3.5),
    ("chair", "recliner", 3.4),
    ("chair", "loveseat", 3.2),
    ("chair", "throne", 3.4),
    ("chair", "stool", 3.1),
    ("chair", "chair", 3.0),
    ("chair", "bench", 2.8),
    ("chair", "couch", 2.9),
    ("chair", "sofa", 3.0),
    ("chair", "seat", 2.3),
    # Spaceship & spacecraft
    ("spaceship", "space ship", 4.0),
    ("spaceship", "space craft", 4.0),
    ("spaceship", "star fighter", 4.0),
    ("spaceship", "starfighter", 3.8),
    ("spaceship", "space shuttle", 4.0),
    ("spaceship", "space cruiser", 4.0),
    ("spaceship", "spaceship", 3.6),
    ("spaceship", "spacecraft", 3.6),
    ("spaceship", "starship", 3.6),
    ("spaceship", "battleship", 3.2),
    ("spaceship", "freighter", 3.0),
    ("spaceship", "interceptor", 3.2),
    ("spaceship", "shuttle", 3.2),
    ("spaceship", "cruiser", 2.9),
    ("spaceship", "fighter", 2.4),
    ("spaceship", "rocket", 3.2),
    ("spaceship", "orbiter", 3.1),
    ("spaceship", "dropship", 3.4),
    # Castle & architecture
    ("castle", "medieval castle", 4.2),
    ("castle", "fantasy castle", 4.2),
    ("castle", "watch tower", 3.8),
    ("castle", "watchtower", 3.6),
    ("castle", "guard tower", 3.8),
    ("castle", "stronghold", 3.5),
    ("castle", "skyscraper", 3.4),
    ("castle", "cathedral", 3.4),
    ("castle", "fortress", 3.6),
    ("castle", "citadel", 3.6),
    ("castle", "mansion", 3.2),
    ("castle", "cottage", 3.2),
    ("castle", "building", 3.1),
    ("castle", "palace", 3.4),
    ("castle", "temple", 3.1),
    ("castle", "castle", 3.6),
    ("castle", "tower", 2.6),
    ("castle", "house", 3.0),
    ("castle", "fort", 3.2),
    ("castle", "keep", 2.5),
    ("castle", "villa", 3.0),
    ("castle", "architecture", 2.4),
    # Robot & mech
    ("robot", "humanoid robot", 4.2),
    ("robot", "combat robot", 4.0),
    ("robot", "battle mech", 4.0),
    ("robot", "mech suit", 4.0),
    ("robot", "bipedal robot", 4.0),
    ("robot", "sci fi robot", 4.0),
    ("robot", "robot", 3.6),
    ("robot", "humanoid", 3.3),
    ("robot", "automaton", 3.4),
    ("robot", "android", 3.5),
    ("robot", "cyborg", 3.4),
    ("robot", "mecha", 3.4),
    ("robot", "mech", 3.3),
    ("robot", "droid", 3.3),
    ("robot", "golem", 2.9),
    ("robot", "bot", 2.8),
    # Explicit simple shapes / props (only when directly named)
    ("crate", "storage crate", 3.8),
    ("crate", "wooden crate", 3.8),
    ("crate", "supply crate", 3.8),
    ("crate", "crate", 3.0),
    ("crate", "treasure chest", 3.6),
    ("crate", "chest", 2.6),
    ("sphere", "crystal orb", 3.6),
    ("sphere", "sphere", 3.0),
    ("sphere", "orb", 2.9),
    ("sphere", "ball", 2.7),
    ("sphere", "planet", 2.8),
    ("sphere", "globe", 2.8),
    ("cylinder", "greek pillar", 3.8),
    ("cylinder", "stone pillar", 3.8),
    ("cylinder", "cylinder", 3.0),
    ("cylinder", "column", 3.0),
    ("cylinder", "pillar", 3.0),
    ("cylinder", "tube", 2.6),
    ("torus", "torus", 3.0),
    ("torus", "donut", 2.9),
    ("torus", "doughnut", 2.9),
    ("torus", "ring", 2.7),
    ("cone", "pyramid", 3.0),
    ("cone", "cone", 3.0),
)

_SUBTYPE_PATTERNS: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "car": (
        ("hypercar", ("hypercar", "supercar", "concept car", "exotic")),
        ("race_car", ("race car", "racecar", "racing car", "f1", "formula 1", "gt")),
        ("electric_car", ("electric car", "electric vehicle", "ev", "electric")),
        ("sports_car", ("sports car", "sport car", "sportscar", "coupe", "roadster", "convertible", "muscle car")),
        ("suv", ("suv", "jeep", "crossover", "offroad", "off road")),
        ("truck", ("truck", "pickup")),
        ("rover", ("rover", "buggy")),
        ("sedan", ("sedan", "hatchback", "taxi", "limousine")),
    ),
    "table": (
        ("round_table", ("round", "circular", "pedestal")),
        ("desk", ("desk", "workstation", "workbench", "study", "office")),
        ("coffee_table", ("coffee table", "low table", "side table", "end table")),
        ("dining_table", ("dining table", "conference table", "banquet", "dining")),
    ),
    "chair": (
        ("office_chair", ("office chair", "gaming chair", "swivel chair", "rolling", "desk chair", "swivel", "office")),
        ("throne", ("throne", "royal")),
        ("sofa", ("sofa", "couch", "loveseat", "bench")),
        ("armchair", ("armchair", "lounge chair", "recliner", "armrest", "armrests")),
        ("stool", ("stool", "bar stool")),
        ("dining_chair", ("dining chair", "wooden chair", "accent chair")),
    ),
    "spaceship": (
        ("fighter", ("starfighter", "star fighter", "fighter", "interceptor", "x wing")),
        ("shuttle", ("shuttle", "dropship", "transport", "lander")),
        ("rocket", ("rocket", "capsule", "orbiter")),
        ("cruiser", ("cruiser", "battleship", "destroyer", "freighter", "capital")),
    ),
    "castle": (
        ("skyscraper", ("skyscraper", "highrise", "office tower")),
        ("building", ("building", "mansion", "villa", "temple", "cathedral")),
        ("house", ("house", "cottage", "cabin")),
        ("fortress", ("fortress", "citadel", "stronghold", "fort")),
        ("tower", ("watchtower", "watch tower", "guard tower", "tower")),
    ),
    "robot": (
        ("mech", ("mech", "mecha", "battle mech", "mech suit", "combat")),
        ("android", ("android", "cyborg")),
        ("humanoid", ("humanoid", "bipedal", "biped", "walking")),
    ),
}

_COLOR_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("red", ("red", "crimson", "scarlet", "ruby", "maroon", "burgundy", "cherry")),
    ("blue", ("blue", "navy", "azure", "cobalt", "sapphire", "indigo")),
    ("cyan", ("cyan", "turquoise", "teal", "aqua")),
    ("green", ("green", "emerald", "forest", "olive", "lime", "sage")),
    ("yellow", ("yellow", "amber", "canary")),
    ("gold", ("gold", "golden", "brass", "bronze")),
    ("orange", ("orange", "copper", "rust", "tangerine")),
    ("purple", ("purple", "violet", "lavender", "plum", "magenta")),
    ("pink", ("pink", "rose", "coral")),
    ("white", ("white", "ivory", "snow", "pearl", "cream")),
    ("black", ("black", "obsidian", "jet", "ebony", "charcoal")),
    ("silver", ("silver", "chrome", "platinum", "metallic gray", "steel gray", "aluminum", "aluminium")),
    ("gray", ("gray", "grey", "slate", "graphite", "ash")),
    ("brown", ("brown", "mahogany", "chestnut", "tan", "beige", "espresso")),
)

_MATERIAL_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("carbon_fiber", ("carbon fiber", "carbon fibre", "carbon")),
    ("oak", ("oak",)),
    ("walnut", ("walnut",)),
    ("wood", ("wood", "wooden", "timber", "pine", "maple", "mahogany", "birch", "teak", "plywood")),
    ("glass", ("glass", "crystal", "transparent", "tinted", "visor")),
    ("chrome", ("chrome", "mirror finish")),
    ("steel", ("steel", "stainless", "iron", "titanium", "alloy")),
    ("gold", ("gold", "golden", "brass", "bronze", "copper")),
    ("metal", ("metal", "metallic", "aluminum", "aluminium", "brushed metal")),
    ("stone", ("stone", "granite", "marble", "limestone", "cobblestone", "rock")),
    ("brick", ("brick", "masonry", "concrete")),
    ("leather", ("leather", "upholstered", "cushion", "padded", "fabric", "velvet")),
    ("rubber", ("rubber",)),
    ("plastic", ("plastic", "matte plastic", "acrylic", "polymer")),
)

_STYLE_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("futuristic", ("futuristic", "sci fi", "scifi", "cyberpunk", "sleek", "advanced", "next gen", "alien", "space age")),
    ("minimalist", ("minimalist", "minimal", "scandinavian", "clean", "simple", "basic", "sleek modern")),
    ("medieval", ("medieval", "fantasy", "gothic", "ancient", "vintage", "rustic", "old", "weathered", "historic")),
    ("industrial", ("industrial", "heavy", "tactical", "military", "mechanical", "armored", "armoured")),
    ("realistic", ("realistic", "detailed", "photorealistic", "high detail", "intricate")),
    ("low_poly", ("low poly", "lowpoly", "stylized", "blocky", "faceted")),
    ("modern", ("modern", "contemporary", "executive", "luxury")),
)

_FEATURE_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("aerodynamic", ("aerodynamic", "aero", "streamlined", "sleek", "low slung")),
    ("tapered", ("tapered", "slender", "angled", "splayed")),
    ("articulated", ("articulated", "jointed", "mechanical", "posable")),
    ("electric", ("electric", "battery", "zero emission", "ev")),
    ("armored", ("armored", "armoured", "heavy", "reinforced", "shielded")),
    ("tall", ("tall", "towering", "high", "elongated")),
    ("wide", ("wide", "broad", "massive", "large", "big", "huge")),
    ("compact", ("compact", "small", "mini", "tiny", "petite")),
    ("rounded", ("round", "rounded", "circular", "curved", "smooth")),
    ("detailed", ("detailed", "complex", "intricate", "complete", "full")),
)

_COMPONENT_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("spoiler", ("spoiler", "rear wing", "wing", "wings")),
    ("headlights", ("headlight", "headlights", "front light", "lights")),
    ("taillights", ("taillight", "taillights", "rear light", "brake light")),
    ("mirrors", ("mirror", "mirrors", "side mirror")),
    ("grille", ("grille", "grill", "intake")),
    ("bumpers", ("bumper", "bumpers", "diffuser", "splitter")),
    ("wheels", ("wheel", "wheels", "tire", "tires", "tyre", "tyres", "rim", "rims", "alloy")),
    ("doors", ("door", "doors")),
    ("windows", ("window", "windows", "windshield", "windscreen", "canopy", "cockpit")),
    ("drawers", ("drawer", "drawers", "storage")),
    ("tapered_legs", ("tapered leg", "tapered legs", "four legs", "4 legs")),
    ("armrests", ("armrest", "armrests", "arms")),
    ("headrest", ("headrest",)),
    ("cushion", ("cushion", "padded", "pillow")),
    ("engine_pods", ("engine", "engines", "engine pod", "engine pods", "nacelle", "nacelles")),
    ("thrusters", ("thruster", "thrusters", "booster", "boosters", "exhaust", "nozzle")),
    ("towers", ("tower", "towers", "turret", "turrets", "spire", "spires")),
    ("battlements", ("battlement", "battlements", "crenellation", "crenellations", "parapet")),
    ("gate", ("gate", "gatehouse", "drawbridge", "portcullis", "entrance")),
    ("walls", ("wall", "walls", "courtyard")),
    ("articulated_arms", ("articulated arm", "articulated arms", "mechanical arm", "mechanical arms", "joints", "fingers", "hands")),
    ("visor", ("visor", "eye", "eyes", "optic", "optics")),
    ("antenna", ("antenna", "radar", "sensor", "dish")),
)


def _normalize_text(prompt: str) -> str:
    """Lowercase and normalize punctuation/hyphens into clean whitespace-delimited text."""
    text = (prompt or "").lower().strip()
    # Replace hyphens/underscores/slashes with spaces so "sports-car" or "sci-fi" match cleanly
    text = re.sub(r"[-_/]+", " ", text)
    # Remove punctuation other than word chars and spaces
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _term_pattern(term: str) -> re.Pattern[str]:
    """Compile a word-boundary regex allowing simple plural 's'/'es' on the final token."""
    escaped = re.escape(term)
    if term.endswith(("s", "x", "z", "ch", "sh")):
        suffix = r"(?:es)?"
    elif term.endswith("y") and len(term) > 2 and term[-2] not in "aeiou":
        # allow e.g. buggy -> buggies
        escaped = re.escape(term[:-1]) + r"(?:y|ies)"
        suffix = ""
    else:
        suffix = r"s?"
    return re.compile(rf"\b{escaped}{suffix}\b")


_COMPILED_CATEGORY_TERMS: tuple[tuple[str, str, float, re.Pattern[str]], ...] = tuple(
    (cat, term, weight, _term_pattern(term)) for cat, term, weight in _CATEGORY_TERMS
)


def _extract_matches(
    normalized: str,
    table: tuple[tuple[str, tuple[str, ...]], ...],
) -> tuple[str, ...]:
    hits: list[tuple[int, str]] = []
    for label, phrases in table:
        earliest: int | None = None
        for phrase in phrases:
            match = _term_pattern(phrase).search(normalized)
            if match is not None:
                if earliest is None or match.start() < earliest:
                    earliest = match.start()
        if earliest is not None:
            hits.append((earliest, label))
    hits.sort(key=lambda item: item[0])
    return tuple(label for _, label in hits)


def _classify_category(normalized: str) -> tuple[str | None, float, tuple[str, ...]]:
    """Classify the primary object category using phrase weights and clause priority."""
    if not normalized:
        return None, 0.0, ()

    # Split off trailing prepositional modifiers like "with four chairs" / "next to a castle"
    # so the main subject gets a strong priority bonus over secondary mentioned nouns.
    clause_split = re.split(
        r"\b(?:with|featuring|including|next to|beside|near|holding|on top of|carrying|surrounded by)\b",
        normalized,
        maxsplit=1,
    )
    primary_clause = clause_split[0].strip()

    scores: dict[str, float] = {}
    matched: dict[str, list[str]] = {}
    best_single_weight: dict[str, float] = {}
    longest_span: dict[str, int] = {}

    for category, term, weight, pattern in _COMPILED_CATEGORY_TERMS:
        match = pattern.search(normalized)
        if match is None:
            continue

        effective_weight = weight
        # Strong bonus when the term appears in the primary subject clause
        if pattern.search(primary_clause) is not None:
            effective_weight += 1.5
        # Slight bonus for terms appearing later inside the primary clause (head noun in English)
        span_len = len(term.split())
        if span_len > longest_span.get(category, 0):
            longest_span[category] = span_len
            effective_weight += 0.35 * (span_len - 1)

        if category not in scores:
            scores[category] = effective_weight
            matched[category] = [term]
            best_single_weight[category] = effective_weight
        else:
            # Avoid double-counting overlapping sub-terms inflating a category unfairly;
            # keep the strongest match plus a modest supporting bonus.
            if term not in matched[category]:
                if effective_weight > best_single_weight[category]:
                    scores[category] += (effective_weight - best_single_weight[category]) + 0.35
                    best_single_weight[category] = effective_weight
                else:
                    scores[category] += 0.2
                matched[category].append(term)

    if not scores:
        return None, 0.0, ()

    # Prefer higher score; tie-break by primary-clause appearance / longer phrase
    ranked = sorted(
        scores.items(),
        key=lambda item: (item[1], longest_span.get(item[0], 0)),
        reverse=True,
    )
    top_cat, top_score = ranked[0]

    # Simple normalized confidence metric (0.0 .. 1.0)
    confidence = min(1.0, top_score / 6.0)
    return top_cat, confidence, tuple(matched[top_cat])


def interpret_prompt(prompt: str) -> ParsedPrompt:
    """Deterministically parse a natural language 3D asset prompt into structured metadata."""
    raw = (prompt or "").strip()
    normalized = _normalize_text(raw)

    category, confidence, matched_terms = _classify_category(normalized)

    subtype: str | None = None
    if category and category in _SUBTYPE_PATTERNS:
        for sub_name, phrases in _SUBTYPE_PATTERNS[category]:
            if any(_term_pattern(p).search(normalized) for p in phrases):
                subtype = sub_name
                break

    colors = _extract_matches(normalized, _COLOR_PATTERNS)
    materials = _extract_matches(normalized, _MATERIAL_PATTERNS)
    styles = _extract_matches(normalized, _STYLE_PATTERNS)
    style = styles[0] if styles else "standard"
    geometric_features = _extract_matches(normalized, _FEATURE_PATTERNS)
    components = _extract_matches(normalized, _COMPONENT_PATTERNS)

    word_count = len(normalized.split()) if normalized else 0
    detail_score = (
        len(components) * 2
        + len(geometric_features)
        + len(materials)
        + (1 if style != "standard" else 0)
        + (2 if word_count >= 10 else (1 if word_count >= 5 else 0))
    )
    if detail_score >= 5 or "detailed" in geometric_features or subtype in {"hypercar", "sports_car", "office_chair", "mech"}:
        complexity = "detailed"
    elif detail_score >= 2 or word_count >= 4:
        complexity = "standard"
    else:
        complexity = "simple"

    return ParsedPrompt(
        raw_prompt=raw,
        normalized_prompt=normalized,
        category=category,
        subtype=subtype,
        components=components,
        materials=materials,
        colors=colors,
        style=style,
        geometric_features=geometric_features,
        complexity=complexity,
        confidence=confidence,
        matched_terms=matched_terms,
    )
