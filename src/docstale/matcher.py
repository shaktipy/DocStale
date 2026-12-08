"""Deterministic name-based matcher pairing SymbolChange records with DocSections (Filter 2)."""

from docstale.models import DocSection, Suspect, SymbolChange


def _match_strength(change: SymbolChange, code_refs: set[str]) -> int:
    """Return match strength: 3=qualified, 2=short symbol, 1=parameter, 0=none."""
    if change.symbol in code_refs:
        return 3
    short_name = change.symbol.split(".")[-1]
    if short_name in code_refs:
        return 2
    if change.change_type in {"signature", "default"}:
        for param in change.param_names:
            if len(param) >= 2 and param in code_refs:
                return 1
    return 0


def find_suspects(changes: list[SymbolChange], sections: list[DocSection]) -> list[Suspect]:
    """Match changed symbols to doc sections, group per section, and sort by match strength."""
    if not changes or not sections:
        return []

    scored: list[tuple[tuple[int, int, int], Suspect]] = []
    for section in sections:
        refs = set(section.code_refs)
        matched_changes: list[SymbolChange] = []
        total_strength = 0
        max_strength = 0
        for change in changes:
            strength = _match_strength(change, refs)
            if strength > 0:
                matched_changes.append(change)
                total_strength += strength
                max_strength = max(max_strength, strength)
        if matched_changes:
            suspect = Suspect(section=section, changes=matched_changes)
            scored.append(((max_strength, total_strength, len(matched_changes)), suspect))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [suspect for _, suspect in scored]
