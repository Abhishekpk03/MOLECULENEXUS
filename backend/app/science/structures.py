import io
import math

from fastapi import HTTPException

from .chemistry import parse_pdb


WATER = {"HOH", "WAT", "DOD"}


def cif_tokens(text: str):
    lines = iter(text.splitlines())
    for line in lines:
        if line.startswith(";"):
            block = [line[1:]]
            for following in lines:
                if following.startswith(";"):
                    break
                block.append(following)
            else:
                raise ValueError("Unterminated mmCIF text field")
            yield "\n".join(block), True
            continue
        index = 0
        while index < len(line):
            if line[index].isspace():
                index += 1
                continue
            if line[index] == "#":
                break
            start = index
            if line[start] in {"'", '"'}:
                delimiter = line[start]
                index = start + 1
                while index < len(line) and (line[index] != delimiter or
                                             index + 1 < len(line) and not line[index + 1].isspace()):
                    index += 1
                if index >= len(line):
                    raise ValueError("Unterminated mmCIF quote")
                yield line[start + 1:index], True
                index += 1
            else:
                while index < len(line) and not line[index].isspace():
                    index += 1
                yield line[start:index], False


def atom_site_fields(text: str) -> dict:
    """Read the coordinate and missing-residue categories in a single mmCIF data block."""
    tokens = iter(cif_tokens(text))
    data: dict[str, list] = {}
    current = next(tokens, None)
    categories = ("_atom_site.", "_pdbx_unobs_or_zero_occ_residues.")
    while current:
        name, quoted = current
        current = next(tokens, None)
        if not quoted and name.lower() == "loop_":
            fields = []
            while current and not current[1] and current[0].startswith("_"):
                fields.append(current[0])
                current = next(tokens, None)
            if not fields:
                raise ValueError("Empty mmCIF loop")
            kept = {index: field for index, field in enumerate(fields) if field.startswith(categories)}
            for field in kept.values():
                if field in data:
                    raise ValueError("Multiple coordinate data blocks")
                data[field] = []
            column = 0
            while current:
                value, quoted = current
                if not quoted and (value.startswith("_") or value.lower().startswith(("data_", "save_")) or value.lower() in {"loop_", "stop_", "global_"}):
                    break
                if column in kept:
                    data[kept[column]].append(value)
                column = (column + 1) % len(fields)
                current = next(tokens, None)
            if column:
                raise ValueError("Partial row in mmCIF loop")
        elif not quoted and name.startswith("_"):
            if not current:
                raise ValueError("Missing value in mmCIF field")
            if name.startswith(categories):
                data[name] = [current[0]]
            current = next(tokens, None)
    return data


def structure_coordinates(text: str, format: str) -> dict:
    if format == "pdb":
        # Use the first coordinate model consistently for geometry.
        coordinates = parse_pdb(text.split("\nENDMDL", 1)[0])
        coordinates["missing_residues"] = [line[15:].strip() for line in text.splitlines()
                                           if line.startswith("REMARK 465") and len(line) >= 25 and line[22:26].strip().lstrip("-").isdigit()][:500]
        coordinates["parser"] = "nexus-pdb-1"
        return coordinates
    try:
        try:
            from Bio.PDB.MMCIF2Dict import MMCIF2Dict
        except (ImportError, OSError):
            data = atom_site_fields(text)
            parser = "nexus-mmcif-atom-site-1"
        else:
            data = MMCIF2Dict(io.StringIO(text))
            parser = "biopython-mmcif"
        model = data.get("_atom_site.pdbx_PDB_model_num", ["1"])
        numbers = data["_atom_site.id"]
        if len(numbers) > 150000:
            raise ValueError()
        chain_ids = data.get("_atom_site.auth_asym_id") or data["_atom_site.label_asym_id"]
        residue_ids = data.get("_atom_site.auth_seq_id") or data["_atom_site.label_seq_id"]
        insertion = data.get("_atom_site.pdbx_PDB_ins_code", [])
        altloc = data.get("_atom_site.label_alt_id", [])
        atoms = []
        for index, serial in enumerate(numbers):
            if len(model) > index and model[index] != model[0]:
                continue
            x, y, z = (float(data[f"_atom_site.Cartn_{axis}"][index]) for axis in "xyz")
            if not all(math.isfinite(value) for value in (x, y, z)):
                raise ValueError()
            residue_id = residue_ids[index]
            if residue_id in {"?", "."}:
                # Preserve non-polymer atoms when a label sequence identifier is absent.
                residue_id = serial
            atoms.append({"serial": int(serial), "name": data["_atom_site.label_atom_id"][index],
                          "residue": data["_atom_site.label_comp_id"][index], "chain": chain_ids[index], "resi": int(residue_id),
                          "x": x, "y": y, "z": z, "element": data["_atom_site.type_symbol"][index],
                          "hetero": data["_atom_site.group_PDB"][index] == "HETATM",
                          "insertion": insertion[index] if len(insertion) > index and insertion[index] not in {"?", "."} else "",
                          "altloc": altloc[index] if len(altloc) > index and altloc[index] not in {"?", "."} else ""})
        if not atoms:
            raise ValueError()
    except (KeyError, ValueError, TypeError, IndexError) as error:
        raise HTTPException(422, "The mmCIF record has missing or invalid atomic coordinates.") from error
    return {"atoms": atoms, "chain_ids": sorted({atom["chain"] for atom in atoms}), "atom_count": len(atoms), "parser": parser,
            "missing_residues": data.get("_pdbx_unobs_or_zero_occ_residues.auth_seq_id", [])[:500]}


def residue_key(atom: dict) -> tuple:
    return atom["chain"], atom["resi"], atom["insertion"], atom["residue"]


def bound_ligands(atoms: list[dict]) -> dict[tuple, list[dict]]:
    ligands: dict[tuple, list[dict]] = {}
    for atom in atoms:
        if atom["hetero"] and atom["residue"] not in WATER and atom["element"].upper() not in {"H", "D"}:
            ligands.setdefault(residue_key(atom), []).append(atom)
    return {key: group for key, group in ligands.items() if len(group) >= 3}


def structure_summary(coordinates: dict) -> dict:
    atoms = coordinates["atoms"]
    residues = {residue_key(atom) for atom in atoms if not atom["hetero"]}
    return {"residue_count": len(residues), "missing_residues_reported": coordinates["missing_residues"], "parser": coordinates["parser"],
            "alternate_location_count": sum(bool(atom["altloc"]) for atom in atoms),
            "ligands": [{"chain": key[0], "residue_number": key[1], "insertion": key[2], "name": key[3], "heavy_atoms": len(ligand)}
                        for key, ligand in bound_ligands(atoms).items()]}


def ligand_contacts(coordinates: dict, ligand_key: tuple, radius: float) -> dict:
    atoms = coordinates["atoms"]
    ligand = bound_ligands(atoms).get(ligand_key)
    if not ligand or len(ligand) > 500:
        raise HTTPException(422, "Choose a listed bound component with 3–500 heavy atoms.")
    axes = ("x", "y", "z")
    bounds = {axis: (min(atom[axis] for atom in ligand) - radius, max(atom[axis] for atom in ligand) + radius) for axis in axes}
    neighbors = {}
    for atom in atoms:
        if atom["hetero"] or atom["element"].upper() in {"H", "D"}:
            continue
        if not all(bounds[axis][0] <= atom[axis] <= bounds[axis][1] for axis in axes):
            continue
        distance = min(math.dist([atom[axis] for axis in axes], [other[axis] for axis in axes]) for other in ligand)
        key = residue_key(atom)
        if distance <= radius and (key not in neighbors or distance < neighbors[key]):
            neighbors[key] = distance
    if not neighbors:
        raise HTTPException(422, "The selected component has no polymer residue contacts within this radius.")
    return {"center": [sum(atom[axis] for atom in ligand) / len(ligand) for axis in axes],
            "residues": [{"chain": key[0], "resi": key[1], "insertion": key[2], "residue": key[3], "minimum_distance_angstrom": round(distance, 3)}
                         for key, distance in sorted(neighbors.items(), key=lambda pair: (pair[1], pair[0]))]}
