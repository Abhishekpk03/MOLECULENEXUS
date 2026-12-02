import math
from fastapi import HTTPException
from .chemistry import parse_mol_coordinates


def validate_graphics(data: dict, coordinates: dict, protein_coordinates: dict | None = None) -> None:
    """Reject overlay mappings and contact geometry inconsistent with a real file."""
    count = coordinates["atom_count"]
    ligand_positions = {tuple(round(atom[axis], 3) for axis in ("x", "y", "z")) for atom in coordinates["atoms"]}
    protein_positions = {tuple(round(atom[axis], 3) for axis in ("x", "y", "z")) for atom in (protein_coordinates or {}).get("atoms", [])}
    for overlay in data.get("atom_overlays", []):
        if overlay.get("kind") not in {"uncertainty", "model_disagreement"}:
            raise HTTPException(422, "The atom-overlay kind is unsupported.")
        if not isinstance(overlay.get("values"), dict) or not overlay["values"] or not overlay.get("coordinate_sha256") or not overlay.get("method") or not overlay.get("unit"):
            raise HTTPException(422, "Atom overlays require values, a coordinate hash, method and unit.")
        for atom_index, value in overlay["values"].items():
            if not str(atom_index).isdigit() or not 1 <= int(atom_index) <= count or not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                raise HTTPException(422, "The per-atom overlay contains an invalid atom mapping or numeric value.")
    for interaction in data.get("interactions", []):
        if interaction.get("kind") not in {"hydrogen_bond", "hydrophobic_contact"} or not protein_positions:
            raise HTTPException(422, "Contacts require a supported annotation kind and an aligned protein coordinate file.")
        if not interaction.get("method") or not interaction.get("coordinate_sha256"):
            raise HTTPException(422, "Interaction annotations require their method and coordinate-frame hash.")
        for name in ("start", "end"):
            atom = interaction.get(name, {})
            if any(not isinstance(atom.get(axis), (int, float)) or not math.isfinite(atom[axis]) for axis in ("x", "y", "z")):
                raise HTTPException(422, "Interaction annotations require finite real-file coordinates.")
        start, end = interaction["start"], interaction["end"]
        if tuple(round(start[axis], 3) for axis in ("x", "y", "z")) not in ligand_positions or tuple(round(end[axis], 3) for axis in ("x", "y", "z")) not in protein_positions:
            raise HTTPException(422, "Contact atoms are absent from the pinned ligand or protein frame.")
        distance = math.dist([start[axis] for axis in ("x", "y", "z")], [end[axis] for axis in ("x", "y", "z")])
        if abs(distance - float(interaction.get("distance", -1))) > .05:
            raise HTTPException(422, "Reported interaction distance disagrees with its coordinate geometry.")
