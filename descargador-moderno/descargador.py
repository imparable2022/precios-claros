"""Consulta precios de sucursal y los guarda en SQLite sin bajar el ZIP."""
import argparse
import datetime as dt
from decimal import Decimal, InvalidOperation
import json
import os
import re
import sqlite3
import sys
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

URL = "https://argentinadata.mymcps.dev/api/v1/sepa/sucursal-barata"
BRANCH = "2-1-368"
LAT, LON = "-29.140980", "-59.644660"

class DataError(Exception):
    pass

def valid_code(code):
    if not re.fullmatch(r"[0-9]{8}|[0-9]{12,14}", code):
        raise DataError(f"Código de barras inválido: {code}")
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i,d in enumerate(reversed(code[:-1])))
    if (-total) % 10 != int(code[-1]):
        raise DataError(f"Dígito verificador incorrecto: {code}")
    return code

def parse_batch(payload, codes):
    items = payload.get("resultados_por_ean")
    if not isinstance(items, list) or len(items) != len(codes):
        raise DataError("La API no devolvió una respuesta por código.")
    found = []
    for item, code in zip(items, codes):
        if item.get("ean_ingresado") != code:
            raise DataError("La API devolvió los códigos en un orden inesperado.")
        if item.get("estado") != "ok":
            if item.get("estado") == "sin_datos" and item.get("motivo_sin_datos") != "error_consulta":
                continue
            raise DataError(f"No se pudo verificar la consulta para {code}.")
        if str(item.get("ean", "")).zfill(14) != code.zfill(14):
            raise DataError(f"La API cambió el código solicitado: {code}.")
        result = item.get("resultado")
        if not isinstance(result, dict) or not isinstance(result.get("sucursales"), list):
            raise DataError(f"La respuesta de sucursales no tiene el formato esperado: {code}.")
        matches = [row for row in result["sucursales"] if row.get("sucursal_id") == BRANCH and
                   row.get("disponibilidad") == "con_precio_propio" and row.get("precio_es_de_cadena") is not True]
        if len(matches) > 1:
            raise DataError(f"La API duplicó la sucursal para {code}.")
        if not matches:
            continue
        row = matches[0]
        try:
            date = dt.date.fromisoformat(row["precio_sucursal_confirmado_al"]).isoformat()
            price = Decimal(str(row["precio_sucursal"]))
            if not price.is_finite() or price <= 0 or price.as_tuple().exponent < -2:
                raise ValueError
        except (KeyError, TypeError, ValueError, InvalidOperation):
            raise DataError(f"Precio o fecha de la sucursal inválidos para {code}.") from None
        found.append((BRANCH, code, date, int(price * 100), "SEPA vía Argentina Data MCP"))
    return found

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def fetch(codes, token, opener=None):
    opener = opener or build_opener(NoRedirect()).open
    query = urlencode({"eans": ",".join(codes), "latitud": LAT, "longitud": LON, "radio_metros": 1500})
    request = Request(URL + "?" + query, headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
    try:
        with opener(request, timeout=20) as response:
            raw = response.read(4_000_001)
            if len(raw) > 4_000_000:
                raise DataError("Respuesta demasiado grande.")
            return parse_batch(json.loads(raw), codes)
    except HTTPError as e:
        raise DataError(f"La API devolvió HTTP {e.code}. Verificá la clave, el cupo o la disponibilidad.") from None

def save(path, rows):
    with sqlite3.connect(path, timeout=10) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS observaciones (
            sucursal TEXT NOT NULL, ean TEXT NOT NULL, dia TEXT NOT NULL,
            centavos INTEGER NOT NULL CHECK(centavos > 0), fuente TEXT NOT NULL,
            PRIMARY KEY(sucursal, ean, dia, fuente)
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS obs_ultimo ON observaciones(sucursal, ean, dia DESC)")
        db.executemany("""INSERT INTO observaciones VALUES (?,?,?,?,?)
          ON CONFLICT(sucursal,ean,dia,fuente) DO UPDATE SET centavos=excluded.centavos""", rows)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ean", nargs="+", help="Uno o varios códigos de barras")
    p.add_argument("--db", default="data.sqlite")
    args = p.parse_args()
    try:
        codes = list(dict.fromkeys(valid_code(code) for code in args.ean))
        token = os.environ.get("ARGDATA_KEY", "").strip()
        if not token:
            raise DataError("Configurá ARGDATA_KEY para consultar la API. No incluyas la clave en el comando ni en Git.")
        rows = []
        for at in range(0, len(codes), 20):
            rows.extend(fetch(codes[at:at + 20], token))
        save(args.db, rows)
        for branch, code, day, centavos, source in rows:
            print(f"{code}: ARS {centavos / 100:.2f} · sucursal {branch} · {day} · {source}")
        missing = sorted(set(codes) - {row[1] for row in rows})
        if missing:
            print("Sin precio confirmado de la sucursal para: " + ", ".join(missing))
        return 0
    except (OSError, ValueError, DataError, sqlite3.Error) as exc:
        print(f"No se guardó la consulta: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    sys.exit(main())
