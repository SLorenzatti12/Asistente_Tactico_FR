"""El bloque se mide igual en el dashboard (Python) y en la interfaz nueva (TypeScript).

bloque.json tiene posiciones y su resultado. Acá se prueba contra `_block_metrics`;
frontend/src/lib/lib.test.ts prueba el mismo archivo contra `medirBloque`.
"""
import json
from pathlib import Path

import pandas as pd
import pytest
from components.map_view import _block_metrics

CASOS = json.loads(Path(__file__).with_name("bloque.json").read_text())


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: c["caso"])
def test_bloque(caso):
    medido = _block_metrics(pd.DataFrame(caso["posiciones"], columns=["field_x", "field_y"], dtype=float))
    assert medido == (None if caso["esperado"] is None else pytest.approx(caso["esperado"], abs=1e-4))
