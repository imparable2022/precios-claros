import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from descargador import BRANCH, DataError, fetch, parse_batch, save, valid_code

EAN = "7793913013467"
def payload(*rows):
    return {"resultados_por_ean": [{"ean_ingresado": EAN, "ean": EAN, "estado": "ok",
             "resultado": {"sucursales": list(rows)}}]}
def price(**kw):
    return dict(dict(sucursal_id=BRANCH, disponibilidad="con_precio_propio", precio_sucursal=2000,
                    precio_sucursal_confirmado_al="2026-12-02"), **kw)
class Tests(unittest.TestCase):
    def test_exact_store(self):
        self.assertEqual(parse_batch(payload(price(sucursal_id="2-1-999"), price()), [EAN])[0][3], 200000)
    def test_reject_chain_average(self):
        self.assertEqual(parse_batch(payload(price(precio_es_de_cadena=True)), [EAN]), [])
    def test_missing(self):
        self.assertEqual(parse_batch(payload(), [EAN]), [])
    def test_bad_price_preserves_integrity(self):
        with self.assertRaises(DataError):
            parse_batch(payload(price(precio_sucursal=0)), [EAN])
    def test_ean_checksum(self):
        self.assertEqual(valid_code(EAN), EAN)
        with self.assertRaises(DataError):
            valid_code("7793913013469")
    def test_fetch_contract(self):
        def response(request, timeout):
            self.assertIn("eans=" + EAN, request.full_url)
            self.assertEqual(request.get_header("Authorization"), "Bearer demo")
            return io.BytesIO(json.dumps(payload(price())).encode())
        self.assertEqual(fetch([EAN], "demo", response)[0][3], 200000)
    def test_idempotent_sqlite_and_correction(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.sqlite"
            save(path, [(BRANCH, EAN, "2026-12-02", 199900, "SEPA oficial")])
            save(path, [(BRANCH, EAN, "2026-12-02", 200000, "SEPA oficial")])
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute("SELECT centavos FROM observaciones").fetchall(), [(200000,)])
