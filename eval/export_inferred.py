"""Write ontology/pytutor_inferred.owl: the ontology with HermiT's inferences materialised.

Open it in Protégé to see the inferred facts (requiresConcept chains, implicatesPrerequisite,
defined-class membership) without running a reasoner. The asserted file, pytutor.owl, remains
the source of truth; this file is evidence only.
Usage: python eval/export_inferred.py
"""
from pathlib import Path

import sys

from owlready2 import World, sync_reasoner

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pytutor.knowledge import load_owl  # noqa: E402
world = World()
onto = load_owl(world, ROOT / "ontology" / "pytutor.owl")
before = len(list(world.as_rdflib_graph()))
with onto:
    sync_reasoner(world, infer_property_values=True, debug=0)
after = len(list(world.as_rdflib_graph()))
out = ROOT / "ontology" / "pytutor_inferred.owl"
onto.save(file=str(out), format="rdfxml")
print(f"asserted triples: {before}  after HermiT: {after}  added: {after - before}")
print(f"wrote {out.relative_to(ROOT)}")
