#!/usr/bin/env python3
"""Importa precios oficiales de La Anónima Reconquista en la base del comparador."""
import argparse
import csv
import datetime
import io
import json
import math
from pathlib import Path
import re
import shutil
import tempfile
import urllib.request
import zipfile

PORTAL = "https://datos.produccion.gob.ar"
META = PORTAL + "/api/3/action/package_show?id=sepa-precios"
STORE = ("2", "1", "368")

def records(z, suffix):
    matching = [n for n in z.namelist() if n.rsplit("/", 1)[-1] == suffix]
    if len(matching) != 1:
        raise ValueError(f"No se encontró un único {suffix}")
    with z.open(matching[0]) as data, io.TextIOWrapper(data, encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="|")

def load_prices(file, day):
    datetime.date.fromisoformat(day)
    prices, ambiguous = {}, set()
    with zipfile.ZipFile(file) as archive:
        members = [n for n in archive.namelist() if re.search(r"comercio-sepa-2_", n)]
        if len(members) != 1:
            raise ValueError("No se encontró un único paquete de La Anónima")
        if members[0].split("/")[0] != day:
            raise ValueError("La fecha del archivo no coincide con el día solicitado")
        with zipfile.ZipFile(io.BytesIO(archive.read(members[0]))) as branch:
            ids = ("id_comercio", "id_bandera", "id_sucursal")
            def key(row):
                return tuple(row.get(i) for i in ids)
            if not any(key(r) == STORE and r.get("sucursales_localidad", "").strip().casefold() == "reconquista"
                       and r.get("sucursales_provincia") == "AR-S" for r in records(branch, "sucursales.csv")):
                raise ValueError("No se encontró la sucursal 368 de Reconquista, Santa Fe")
            for row in records(branch, "productos.csv"):
                ean = row.get("id_producto") or ""
                if key(row) != STORE or row.get("productos_ean") != "1" or not re.fullmatch(r"[0-9]{8}|[0-9]{12,14}", ean):
                    continue
                try:
                    price = float(row.get("productos_precio_lista") or "")
                except ValueError:
                    continue
                if math.isfinite(price) and price > 0:
                    if ean in prices and price != prices[ean]:
                        ambiguous.add(ean)
                    prices[ean] = price
    for ean in ambiguous:
        del prices[ean]
    if not prices:
        raise ValueError("El archivo no contiene precios válidos para la sucursal")
    return prices

def save(db_path, day, prices):
    from decimal import Decimal, ROUND_HALF_UP
    from descargador import BRANCH, save as save_rows
    save_rows(db_path, [(BRANCH, ean, day,
      int((Decimal(str(price)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
      "SEPA oficial") for ean, price in prices.items()])

def latest():
    with urllib.request.urlopen(META, timeout=30) as response:
        resources = json.load(response)["result"]["resources"]
    result = []
    for row in resources:
        match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", row.get("description") or "")
        url = row.get("url") or ""
        if row.get("format") == "ZIP" and match and url.startswith(PORTAL + "/dataset/"):
            result.append((match[1], url))
    return max(result)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", default="data.sqlite")
    p.add_argument("--zip", type=Path)
    p.add_argument("--date")
    args = p.parse_args()
    if bool(args.zip) != bool(args.date):
        p.error("--zip y --date se usan juntos")
    if args.zip:
        day, prices = args.date, load_prices(args.zip, args.date)
    else:
        day, url = latest()
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / "sepa.zip"
            with urllib.request.urlopen(url, timeout=60) as r, file.open("wb") as out:
                shutil.copyfileobj(r, out)
            prices = load_prices(file, day)
    save(args.db, day, prices)
    print(f"La Anónima Reconquista: {len(prices)} precios de lista del {day} (SEPA).")

if __name__ == "__main__":
    main()
