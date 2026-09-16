from __future__ import annotations

from datetime import date
from io import BytesIO

from openpyxl import Workbook
from openpyxl.worksheet.table import Table

HEADERS = [
    "REGISTRO AUTORIZACION",
    "OPS",
    "No. Act",
    "FECHA AUTORIZACIÓN",
    "SUCURSAL",
    "ID",
    "ESTADO DEL ACTA",
    "NIT",
    "RAZON SOCIAL",
    "CIUDAD",
    "MUNICIPIO",
    "ASESOR",
    "FECHA DE PROGRAMACIÓN",
    "HORARIO",
    " REPORTING ",
    "PROGRAMACIÓN 2",
    "EIS",
    "CONTACTO EIS",
    "CORREO EIS",
    "COD. ACTIVIDAD",
    "ACTIVIDAD",
    "PUNTO ORDEN DE SERVICIO",
    "PERSONA CONTACTO",
    "TELEFONO PERSONA DE CONTACTO",
    "OBSERVACIONES",
    "MEDICIÓN CON EQUIPOS OCA",
    "COSTO COMPLETO POSITIVA",
    "COSTO COMPLETO OCA",
    " FECHA ESTIMADA DE CARGUE ",
    "No. DIAS",
    "ESTADO",
    "CUENTAS DE COBRO FREELANCE / FACTURACION LABORATORIO",
    "FECHA FACTURA FREELANCE Y LABORATORIO",
    "OC FREELANCE Y PROVEEDOR",
    "FACTURACIÓN POSITIVA",
]


def synthetic_workbook(rows: int = 1, include_missing_warnings: bool = False) -> bytes:
    workbook = Workbook()
    base = workbook.active
    base.title = "BASE DE PROGRAMACIÓN"
    base.append(HEADERS)
    for index in range(rows):
        record = [None] * len(HEADERS)
        record[0] = None if include_missing_warnings else f"AUT-DEMO-{index + 1}"
        record[1] = f"OPS-DEMO-{index + 1}"
        record[2] = f"ACT-DEMO-{index + 1}"
        record[3] = "01/09/2026"
        record[4] = "Sucursal sintética"
        record[5] = f"EXT-DEMO-{index + 1}"
        record[6] = "PROGRAMADA"
        record[7] = f"90000000{index}-0"
        record[8] = f"Empresa Sintética {index + 1}"
        record[9] = "Bogotá"
        record[10] = "Bogotá D.C."
        record[11] = "Asesor Sintético"
        record[12] = "10/09/2026"
        record[13] = "08:00"
        record[14] = "2026-09"
        record[16] = "EIS Sintético"
        record[17] = "3000000000"
        record[18] = "eis@example.test"
        record[19] = "DEMO-HIG-001"
        record[20] = "Medición sintética, mínimo 3 puntos"
        record[21] = 3
        record[22] = "Contacto Sintético"
        record[23] = "3000000001"
        record[24] = None if include_missing_warnings else "Sin novedad"
        record[25] = "NO"
        record[26] = "$ 300.000"
        record[27] = "$\u00a0150.000"
        record[28] = "17/09/2026"
        base.append(record)
    base.add_table(Table(displayName="BASEPROGRAMACION", ref=f"B1:AI{rows + 1}"))

    tariff = workbook.create_sheet("TARIFAS FINAL ASESOR")
    tariff.append(
        ["Código", "Descripción", "Puntos", "Tarifa Positiva", "Total", "Sin equipo", "Con equipo"]
    )
    tariff.append(
        ["DEMO-HIG-001", "Medición sintética, mínimo 4 puntos", 3, 100000, 300000, 40000, 50000]
    )
    tariff["H23"] = "=#REF!"
    workbook.create_sheet("LISTAS")
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def synthetic_equipment_workbook() -> bytes:
    workbook = Workbook()
    oca = workbook.active
    oca.title = "CALIBRACIÓN EQUIPOS OCA"
    oca.cell(3, 1, "RELACIÓN INFORMACIÓN EQUIPOS")
    oca.cell(4, 1, "No")
    oca.cell(4, 2, "EQUIPO")
    oca.cell(4, 3, "MARCA")
    oca.cell(4, 4, "MODELO")
    oca.cell(4, 5, "N/S")
    oca.cell(5, 1, 1)
    oca.cell(5, 2, "Sonómetro sintético")
    oca.cell(5, 3, "Marca prueba")
    oca.cell(5, 4, "Modelo prueba")
    oca.cell(5, 5, "OCA-SERIE-001")
    oca.cell(5, 20, "Laboratorio sintético")
    oca.cell(5, 21, "Calibración acústica")
    oca.cell(5, 22, "CERT-OCA-001")
    oca.cell(5, 23, date(2026, 1, 15))
    oca.cell(5, 25, date(2027, 1, 15))

    freelance = workbook.create_sheet("CALIBRACIÓN EQUIPOS FREELANCES")
    freelance.cell(3, 1, "RELACIÓN INFORMACIÓN EQUIPOS")
    freelance.cell(4, 1, "No")
    freelance.cell(4, 2, "FREELANCE")
    freelance.cell(4, 3, "EQUIPO")
    freelance.cell(4, 4, "MARCA")
    freelance.cell(4, 5, "MODELO")
    freelance.cell(4, 6, "N/S")
    freelance.cell(5, 1, 1)
    freelance.cell(5, 2, "Responsable sintético")
    freelance.cell(5, 3, "Dosímetro sintético")
    freelance.cell(5, 4, "Marca prueba")
    freelance.cell(5, 5, "Modelo prueba")
    freelance.cell(5, 6, "FREE-SERIE-001")
    freelance.cell(5, 12, date(2026, 12, 10))
    freelance.cell(5, 13, "Laboratorio sintético")
    freelance.cell(5, 14, "Calibración dosimétrica")
    freelance.cell(5, 15, "CERT-FREE-001")
    freelance.cell(5, 16, date(2026, 1, 10))
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()
