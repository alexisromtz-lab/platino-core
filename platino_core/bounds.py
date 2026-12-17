#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
core/bounds.py — Analizador estático de COTAS DURAS (oráculo formal a priori).

HUELLA : HUELLA-CORE-BOUNDS-ANALISIS-ABSTRACTO-20261013
VERSION: core-bounds-v1-20261013
NAMESPACE: core.bounds (importable) · script autónomo (--self-test / --json)

QUE ES
------
Interpretación abstracta (Cousot & Cousot) + aritmética afín con REDONDEO DIRIGIDO
HACIA FUERA sobre IEEE 754 binario 64. Propaga semánticamente formas afines sobre el
código de un integrador o de una guarda numérica y devuelve COTAS DURAS CERRADAS:
o prueba una cota, o devuelve Err(causa). NUNCA emite un intervalo abierto "estimado".

DOS NAMESPACES ORTOGONALES (regla de separación)
------------------------------------------------
  NS1 · EstabilidadEspectral — R, dominio continuo / malla. Invariante: rho <= 1.
  NS2 · CotaFlotante         — F, IEEE 754 binario 64. Radio dirigido hacia +inf.

  Ningún cálculo de NS2 justifica una violación en NS1, y viceversa. Si CFL > cfl_cota
  el motor ABORTA con ESTABILIDAD:CFL_EXCEDIDO *sin evaluar el redondeo*: no se mide el
  error de redondeo sobre una malla que ya es inestable en R.
  (El contrato nombra ese mismo aborto de dos formas — seccion 1 CFL_EXCEDIDO y
  control F1 AMPLIFICACION_EXPONENCIAL; se declaran ambas con objetos propios en el
  banco: F1 CFL>cota,rho<=1 -> CFL_EXCEDIDO; F1b rho>1 -> AMPLIFICACION_EXPONENCIAL.)

UNIVERSO DECLARADO (obligatorio antes de toda cifra)
----------------------------------------------------
  El módulo no imprime ninguna cota sin declarar, en la MISMA salida, el cuádruple:
  motor · precision_bits · u_mach · modo de redondeo (objeto vs analizador) · subnormales.
  Sin ese cuádruple la cifra es desnuda.

CERO DEPENDENCIAS
-----------------
  Sólo biblioteca estándar (math, dataclasses, typing, sys, json, argparse, fractions).
  Prohibido numpy/scipy. Ejecución bit a bit determinista.

SONIDO POR CONSTRUCCIÓN (no por repetición)
-------------------------------------------
  · Toda operación no exacta añade su residuo de redondeo con math.nextafter hacia fuera.
  · La resta correlacionada `alpha*x - beta*x` usa el MISMO objeto x en los dos términos:
    su símbolo propio cancela exactamente -> factor |alpha-beta|, NO |alpha|+|beta|.
    (Esto es lo que evita el WRAPPING EFFECT: la cota crece O(N·u), no O(rho^N).)
  · Toda operación BINARIA genérica entre objetos distintos es conservadora (los radios
    se SUMAN): no se supone compartencia que no esté garantizada por construcción.

DOCTRINA QUE LO GOBIERNA (heredada, no re-descubierta)
------------------------------------------------------
  · un instrumento que sólo INFORMA no protege: aquí hay banco must-fail con causa.
  · el umbral y su DOMINIO se declaran; no se bajan para forzar un verde.
  · un cero que cuadra consigo mismo es un verde falso: hay guarda de "hay algo que medir".
  · una cifra viaja con (forma · N · universo · motor); jamás desnuda.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, ClassVar, List, Optional, Sequence, Tuple, Union

__all__ = [
    "HUELLA", "VERSION", "MOTOR", "PRECISION_BITS", "U_MACH",
    "Universo", "universo_por_defecto",
    "FormaAfin", "bits_garantizados",
    "EstabilidadEspectral", "CotaFlotante",
    "Ok", "Err", "es_ok", "AnalizadorCFL",
    "banco_de_controles", "main",
]

HUELLA = "HUELLA-CORE-BOUNDS-ANALISIS-ABSTRACTO-20261013"
VERSION = "core-bounds-v1-20261013"

# --------------------------------------------------------------------------- #
# 0 · MODELO DE COMA FLOTANTE DECLARADO (el "universo" de toda cota)
# --------------------------------------------------------------------------- #

PRECISION_BITS: int = sys.float_info.mant_dig            # 53
U_MACH: float = 2.0 ** -PRECISION_BITS                   # 1.1102230246251565e-16
RADIX: int = sys.float_info.radix                        # 2
MOTOR = "python{}.{}·stdlib·float64".format(sys.version_info.major, sys.version_info.minor)


@dataclass(frozen=True)
class Universo:
    """Cuádruple declarado contra el que se mide TODA cota. Sin él, cifra desnuda."""
    precision_bits: int
    u_mach: float
    modo_objeto: str        # cómo redondea la SIMULACIÓN que se acota
    modo_analizador: str    # cómo redondea el ANALIZADOR (debe ser cota superior válida)
    subnormales: bool
    motor: str

    def linea(self) -> str:
        return (
            "UNIVERSO DECLARADO: precision={} bits | u_mach={!r} | radix={} "
            "| objeto={} | analizador={} | subnormales={} | motor={}".format(
                self.precision_bits, self.u_mach, RADIX,
                self.modo_objeto, self.modo_analizador, self.subnormales, self.motor,
            )
        )


def universo_por_defecto() -> Universo:
    """Modelo IEEE 754 binario 64 estándar: el objeto ejecuta redondeo-al-más-cercano
    (par); el analizador ACOTA ese modo redondeando HACIA FUERA (cota superior válida)."""
    return Universo(
        precision_bits=PRECISION_BITS,
        u_mach=U_MACH,
        modo_objeto="round-to-nearest-even",
        modo_analizador="dirigido-hacia-fuera(nextafter)",
        subnormales=True,
        motor=MOTOR,
    )


# --------------------------------------------------------------------------- #
# 1 · REDONDEO DIRIGIDO (primitivas de sonido)
# --------------------------------------------------------------------------- #

def sup(x: float) -> float:
    """Cota superior inmediata (hacia +inf)."""
    return math.nextafter(x, math.inf)


def inf_(x: float) -> float:
    """Cota inferior inmediata (hacia -inf)."""
    return math.nextafter(x, -math.inf)


def magnitud_sup(x: float) -> float:
    """Cota superior (hacia +inf) de una magnitud NO NEGATIVA.

    CONSERVA EL CERO: si la magnitud es exactamente 0, su cota es 0 — no se inventa un
    subnormal (5e-324). Sin esta guarda un residuo anónimo nulo arranca en 5e-324 y, al
    multiplicarse por (|a|+|b|) en cada paso de una recurrencia, llega a inf en decenas
    de pasos: sonido pero INÚTIL. Un producto nulo es exacto, no hay error que acotar.
    """
    if x == 0.0:
        return 0.0
    return math.nextafter(abs(x), math.inf)


def bits_garantizados(c: float, r: float) -> int:
    """Bits significativos GARANTIZADOS del centro c con radio (semi-ancho) r.

    r <= 0            -> mantisa completa (PRECISION_BITS)
    c == 0            -> 0   (sin centro no hay dígitos)
    r >= |c|          -> 0   (el radio se come el valor: CERO dígitos)
    si no             -> floor(-log2(r/|c|)), acotado a [0, PRECISION_BITS]
    """
    if r <= 0.0:
        return PRECISION_BITS
    if c == 0.0:
        return 0
    razon = r / abs(c)
    if razon >= 1.0:
        return 0
    return max(0, min(PRECISION_BITS, int(math.floor(-math.log2(razon)))))


# --------------------------------------------------------------------------- #
# 2 · FORMA AFÍN
#     x̂ = c + (residuo propio r, símbolo COMPARTIDO) + (residuo anónimo q) + [-0,+0]
#     cota = [inf_(c - radio), sup(c + radio)] con radio = sup(r) + sup(q)
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class FormaAfin:
    """Forma afín canónica: x̂ = c + r·eta + q·zeta, eta/zeta en [-1,1].

    r : magnitud del residuo PROPIO del objeto. Se comporta como el coeficiente de un
        símbolo COMPARTIDO: escala con signo al multiplicar por constantes y CANCELA
        exactamente cuando el mismo objeto alimenta dos términos de una resta. Es lo
        que atenúa el wrapping effect. Se mantiene >= 0 (el signo lo aporta el operador).
    q : magnitud de residuo ANÓNIMO (no correlacionado con nada). Sólo se suma.
    """
    c: float
    r: float = 0.0
    q: float = 0.0

    NS: ClassVar[str] = "NS2_FP"

    def __post_init__(self) -> None:
        if not (math.isfinite(self.c) and math.isfinite(self.r) and math.isfinite(self.q)):
            raise ValueError("FORMA:NO_FINITA")
        if self.r < 0.0 or self.q < 0.0:
            raise ValueError("FORMA:RADIO_NEGATIVO")

    # -- constructores -------------------------------------------------------
    @staticmethod
    def constante(k: float) -> "FormaAfin":
        return FormaAfin(float(k), 0.0, 0.0)

    # -- lecturas ------------------------------------------------------------
    def radio(self) -> float:
        return magnitud_sup(self.r + self.q)

    def cota(self) -> Tuple[float, float]:
        rad = self.radio()
        return (inf_(self.c - rad), sup(self.c + rad))

    def bits_garantizados(self) -> int:
        return bits_garantizados(self.c, self.radio())

    # -- operaciones ---------------------------------------------------------
    def mas_const(self, k: float) -> "FormaAfin":
        """x̂ + k (k exactamente representable). El redondeo de la suma entra al r propio."""
        c2 = self.c + float(k)
        fresco = magnitud_sup(U_MACH * abs(c2))
        return FormaAfin(c2, magnitud_sup(self.r + fresco), self.q)

    def por_const(self, a: float) -> "FormaAfin":
        """a · x̂ : el residuo propio escala con |a|; el redondeo del producto entra al r."""
        a = float(a)
        c2 = a * self.c
        fresco = magnitud_sup(U_MACH * abs(c2))
        return FormaAfin(c2, magnitud_sup(magnitud_sup(abs(a) * self.r) + fresco),
                         magnitud_sup(abs(a) * self.q))

    def mas(self, o: "FormaAfin") -> "FormaAfin":
        """Conservador: objetos distintos -> los radios se SUMAN."""
        c2 = self.c + o.c
        fresco = magnitud_sup(U_MACH * abs(c2))
        return FormaAfin(c2, magnitud_sup(magnitud_sup(self.r + o.r) + fresco),
                         magnitud_sup(self.q + o.q))

    def menos(self, o: "FormaAfin") -> "FormaAfin":
        """Conservador: objetos distintos -> los radios se SUMAN (no se supone compartencia)."""
        c2 = self.c - o.c
        fresco = magnitud_sup(U_MACH * abs(c2))
        return FormaAfin(c2, magnitud_sup(magnitud_sup(self.r + o.r) + fresco),
                         magnitud_sup(self.q + o.q))

    def resta_correlacionada(self, alpha: float, beta: float) -> "FormaAfin":
        """alpha·x̂ - beta·x̂ usando EL MISMO objeto en ambos términos.

        Sonido por construcción: la incertidumbre delta en x afecta a los dos términos
        como alpha·delta y beta·delta con el MISMO delta -> la resta ve (alpha-beta)·delta.
        De ahí que el residuo propio escale por |alpha-beta| y no por |alpha|+|beta|.
        Los redondeos de los dos productos SON independientes y se suman como magnitudes.
        """
        a = float(alpha)
        b = float(beta)
        ms = magnitud_sup
        ca = a * self.c
        cb = b * self.c
        c2 = ca - cb
        fresco = ms(ms(U_MACH * abs(ca)) + ms(U_MACH * abs(cb)))
        fresco = ms(fresco + ms(U_MACH * abs(c2)))
        r2 = ms(ms(ms(a - b) * self.r) + fresco)
        q2 = ms(ms(abs(a) * self.q) + ms(abs(b) * self.q))
        return FormaAfin(c2, r2, q2)

    def producto(self, o: "FormaAfin") -> "FormaAfin":
        """Producto afín (parte lineal + residuo no lineal de Chebyshev, hacia fuera)."""
        ms = magnitud_sup
        c2 = self.c * o.c
        fresco = ms(U_MACH * abs(c2))
        no_lineal = ms(ms(abs(self.c) * o.r) + ms(abs(o.c) * self.r))
        no_lineal = ms(no_lineal + ms(self.r * o.r))
        anon = ms(ms(abs(self.c) * o.q) + ms(abs(o.c) * self.q))
        anon = ms(anon + ms(self.q * o.q))
        return FormaAfin(c2, ms(no_lineal + fresco), anon)


# --------------------------------------------------------------------------- #
# 3 · RESULTADO (fail-closed: Ok(valor) o Err(causa). Nunca intervalo abierto.)
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class Ok:
    valor: Any


@dataclass(frozen=True)
class Err:
    causa: str


Result = Union[Ok, Err]


def es_ok(r: Result) -> bool:
    return isinstance(r, Ok)


# --------------------------------------------------------------------------- #
# 4 · NAMESPACE 1 — ESTABILIDAD EN R (dominio continuo / malla)
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class EstabilidadEspectral:
    """Invariante: rho_espectral <= 1.0000000000000000 (si no, amplificación exponencial)."""
    cfl: float
    cfl_cota: float
    rho_espectral: float

    NS: ClassVar[str] = "NS1_REAL"

    def __post_init__(self) -> None:
        for nombre, v in (("CFL", self.cfl), ("CFL_COTA", self.cfl_cota),
                          ("RHO", self.rho_espectral)):
            if not math.isfinite(v):
                raise ValueError("ESTABILIDAD:{}_NO_FINITO".format(nombre))
        if self.rho_espectral > 1.0:
            raise ValueError("ESTABILIDAD:AMPLIFICACION_EXPONENCIAL")

    def causa(self) -> str:
        if self.cfl > self.cfl_cota:
            return "ESTABILIDAD:CFL_EXCEDIDO"
        return "ESTABLE"


# --------------------------------------------------------------------------- #
# 5 · NAMESPACE 2 — PROPAGACIÓN EN F (IEEE 754 binario 64)
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class CotaFlotante:
    n_pasos: int
    u_mach: float
    cota_afina: float
    tasa_crecimiento: str            # "LINEAL" (O(N·u)) | "EXPONENCIAL" (O(rho^N))
    bits_garantizados_min: int = PRECISION_BITS
    motor: str = MOTOR

    NS: ClassVar[str] = "NS2_FP"

    def cerrada(self) -> bool:
        return math.isfinite(self.cota_afina) and self.cota_afina >= 0.0

    def firma(self) -> str:
        return "forma={} N={} cota={:.17g} bits>={} u={:.17g} motor={}".format(
            self.tasa_crecimiento, self.n_pasos, self.cota_afina,
            self.bits_garantizados_min, self.u_mach, self.motor,
        )


# --------------------------------------------------------------------------- #
# 6 · EL ANALIZADOR
# --------------------------------------------------------------------------- #

N_MAX_CANCELACION = 6_000_000


class AnalizadorCFL:
    """Oráculo formal a priori. NS1 se evalúa ANTES que NS2 y lo aborta."""

    def __init__(self, universo: Optional[Universo] = None) -> None:
        self.universo = universo or universo_por_defecto()

    # -- NS1 ---------------------------------------------------------------
    def estabilidad(self, cfl: float, cfl_cota: float, rho_espectral: float) -> Result:
        try:
            e = EstabilidadEspectral(float(cfl), float(cfl_cota), float(rho_espectral))
        except ValueError as exc:
            return Err(str(exc))
        causa = e.causa()
        if causa != "ESTABLE":
            return Err(causa)
        return Ok(e)

    # -- NS2 · recurrencia afín cerrada -------------------------------------
    def recurrencia(self, alpha: float, beta: float, n_pasos: int,
                    x0: float = 0.0) -> Result:
        """x_{k+1} = alpha·x_k + beta, N pasos. Cota dura cerrada o Err.

        Fail-closed: si no puede probar una cota cerrada (no finita) -> Err(BOUND:NO_CERRADA);
        si el radio se come al centro (0 dígitos garantizados) -> Err(MANTISA:DESBORDE_DE_RADIO).
        """
        if int(n_pasos) < 0:
            return Err("CONTRATO:N_PASOS_NEGATIVO")
        a = float(alpha)
        b = float(beta)
        x = FormaAfin.constante(float(x0))
        bits_min = PRECISION_BITS
        for _ in range(int(n_pasos)):
            x = x.por_const(a).mas_const(b)
            bg = x.bits_garantizados()
            bits_min = min(bits_min, bg)
            if bg <= 0:
                return Err("MANTISA:DESBORDE_DE_RADIO")
        cota = x.radio()
        if not math.isfinite(cota):
            return Err("BOUND:NO_CERRADA")
        tasa = "EXPONENCIAL" if abs(a) > 1.0 else "LINEAL"
        return Ok(CotaFlotante(int(n_pasos), U_MACH, cota, tasa, bits_min, MOTOR))

    # -- NS2 · cancelación correlacionada (Wilkinson) ------------------------
    def cancelacion(self, alpha: float, beta: float, n_pasos: int,
                    x0: float = 1.0, r0: float = 0.0) -> Result:
        """x_{k+1} = alpha·x_k - beta·x_k (mismo x_k). Detecta desborde de radio."""
        if int(n_pasos) < 0:
            return Err("CONTRATO:N_PASOS_NEGATIVO")
        k, c, r = _cancelacion_inline(float(alpha), float(beta), int(n_pasos),
                                      float(x0), float(r0))
        if k is not None:
            return Err("MANTISA:DESBORDE_DE_RADIO")
        cota = sup(r)
        if not math.isfinite(cota):
            return Err("BOUND:NO_CERRADA")
        tasa = "EXPONENCIAL" if magnitud_sup(float(alpha) - float(beta)) > 1.0 else "LINEAL"
        return Ok(CotaFlotante(int(n_pasos), U_MACH, cota, tasa,
                               bits_garantizados(c, r), MOTOR))

    # -- NS2 · suma vectorial ------------------------------------------------
    def suma(self, valores: Sequence[float]) -> Result:
        acc = FormaAfin.constante(0.0)
        bits_min = PRECISION_BITS
        for v in valores:
            acc = acc.mas_const(float(v))
            bg = acc.bits_garantizados()
            bits_min = min(bits_min, bg)
            if bg <= 0:
                return Err("MANTISA:DESBORDE_DE_RADIO")
        cota = acc.radio()
        if not math.isfinite(cota):
            return Err("BOUND:NO_CERRADA")
        return Ok(CotaFlotante(len(valores), U_MACH, cota, "LINEAL", bits_min, MOTOR))

    # -- Orquestador: separación de namespaces -------------------------------
    def analiza(self, cfl: float, cfl_cota: float, rho_espectral: float,
                alpha: float, beta: float, n_pasos: int, x0: float = 0.0) -> Result:
        """NS1 primero. Si NS1 aborta, NS2 NO se evalúa (el redondeo no se mide
        sobre una malla que ya es inestable en R)."""
        ns1 = self.estabilidad(cfl, cfl_cota, rho_espectral)
        if isinstance(ns1, Err):
            return ns1
        return self.recurrencia(alpha, beta, n_pasos, x0)


# --------------------------------------------------------------------------- #
# 7 · MOTOR INLINE de la cancelación (mismas fórmulas, sin asignar objetos)
# --------------------------------------------------------------------------- #

def _cancelacion_inline(alpha: float, beta: float, n_max: int,
                        x0: float, r0: float) -> Tuple[Optional[int], float, float]:
    """x_{k+1} = alpha·x_k - beta·x_k con el símbolo propio compartido.

    Fórmula idéntica a FormaAfin.resta_correlacionada; se inlinea sólo por coste.
    Su equivalencia bit a bit con el motor de objetos se VERIFICA en el control T2.
    Devuelve (n_disparo | None, c, r): n_disparo = primer paso con r >= |c| (0 dígitos).
    """
    ms = magnitud_sup
    c = float(x0)
    r = float(r0)
    d = ms(alpha - beta)
    for k in range(1, n_max + 1):
        ca = alpha * c
        cb = beta * c
        c2 = ca - cb
        fresco = ms(ms(U_MACH * abs(ca)) + ms(U_MACH * abs(cb)))
        fresco = ms(fresco + ms(U_MACH * abs(c2)))
        r2 = ms(ms(d * r) + fresco)
        c, r = c2, r2
        if r >= abs(c):                      # bits_garantizados(c, r) <= 0
            return k, c, r
    return None, c, r


# --------------------------------------------------------------------------- #
# 8 · BANCO DE CONTROLES (el metro de falsación)
# --------------------------------------------------------------------------- #

def _c(ident: str, rol: str, objeto: str, esperado: str, obtenido: str,
       ok: bool, detalle: str) -> dict:
    return {"id": ident, "rol": rol, "objeto": objeto, "esperado": esperado,
            "obtenido": obtenido, "ok": bool(ok), "detalle": detalle, "rc": 0 if ok else 1}


def banco_de_controles(an: Optional[AnalizadorCFL] = None) -> Tuple[List[dict], int]:
    """Corre P1 · F1 · F1b · F2 · T1 · T2. Devuelve (controles, RC).

    RC: 0 todos se comportan · 20 must-fail que no falla · 21 must-pass que falla
        22 testigo violado · 23 motor inline != motor de objetos.
    """
    an = an or AnalizadorCFL()
    out: List[dict] = []
    rc = 0

    # ---- P1 · must-pass: recurrencia estable amortiguada -------------------
    a, b, n, x0 = 0.5, 0.1, 10_000, 0.0
    res = an.recurrencia(a, b, n, x0)
    if isinstance(res, Err):
        out.append(_c("P1", "must-pass", "0.5x+0.1 N=10000", "cota finita y LINEAL",
                      res.causa, False, "el analizador no emitió cota"))
        rc = 21 if rc == 0 else rc
    else:
        cf = res.valor
        # simulación concreta bit a bit + referencia exacta sobre los MISMOS dobles
        xf = x0
        for _ in range(n):
            xf = a * xf + b
        q = Fraction(0.0)
        fa, fb = Fraction(a), Fraction(b)
        for _ in range(n):
            q = fa * q + fb
        err = abs(Fraction(xf) - q)
        rama_ok = bool(cf.cerrada() and cf.tasa_crecimiento == "LINEAL"
                       and cf.cota_afina < 1e-12 and err <= Fraction(cf.cota_afina))
        if not rama_ok:
            rc = 21 if rc == 0 else rc
        out.append(_c(
            "P1", "must-pass", "x'=0.5x+0.1 · N=10000 · x0=0",
            "Δ̄<1e-12 LINEAL · medido<=Δ̄",
            "Δ̄={:.6e} {} · medido={:.6e}".format(cf.cota_afina, cf.tasa_crecimiento, float(err)),
            rama_ok,
            "DENOMINADOR: cota ABSOLUTA sobre |x| · ref=Fraction(dobles exactos) · "
            + cf.firma()))

    # ---- F1 · must-fail espectral (CFL > cota) -----------------------------
    res = an.estabilidad(1.02, 1.0, 1.0)
    obt = res.causa if isinstance(res, Err) else "ESTABLE"
    ok = obt == "ESTABILIDAD:CFL_EXCEDIDO"
    if not ok:
        rc = 20 if rc == 0 else rc
    out.append(_c("F1", "must-fail", "CFL=1.02 > cota=1.0 · rho=1.0",
                  "ESTABILIDAD:CFL_EXCEDIDO", obt, ok,
                  "NS2_NO_EVALUADO=True (el redondeo no se mide sobre malla inestable)"))

    # ---- F1b · must-fail espectral (rho > 1) -------------------------------
    res = an.estabilidad(0.99, 1.0, 1.0000000000000002)
    obt = res.causa if isinstance(res, Err) else "ESTABLE"
    ok = obt == "ESTABILIDAD:AMPLIFICACION_EXPONENCIAL"
    if not ok:
        rc = 20 if rc == 0 else rc
    out.append(_c("F1b", "must-fail", "rho=1+1ulp > 1 · CFL=0.99",
                  "ESTABILIDAD:AMPLIFICACION_EXPONENCIAL", obt, ok,
                  "invariante del dataclass: rho<=1 fail-closed"))

    # ---- F2 · must-fail de mantisa (Wilkinson / cancelación) ---------------
    A, B = float(2 ** 30), float(2 ** 30 - 1)
    k, c_f, r_f = _cancelacion_inline(A, B, N_MAX_CANCELACION, 1.0, 0.0)
    obt = "MANTISA:DESBORDE_DE_RADIO" if k is not None else "BOUND:NO_CERRADA"
    ok = k is not None
    if not ok:
        rc = 20 if rc == 0 else rc
    inc = r_f / k if k else float("nan")
    out.append(_c(
        "F2", "must-fail", "x'=2^30·x-(2^30-1)·x · N_max={}".format(N_MAX_CANCELACION),
        "MANTISA:DESBORDE_DE_RADIO", obt, ok,
        "N_disparo={} · r>=|c| con c={!r} r={:.6e} · incremento_por_paso≈{:.4e} "
        "(forma LINEAL: (|a|+|b|)·u) · bits>={}".format(
            k, c_f, r_f, inc, bits_garantizados(c_f, r_f))))

    # ---- T1 · testigo independiente (Higham gamma_n) -----------------------
    n_t = 1024
    vals = [1.0 / 3.0] * n_t
    res = an.suma(vals)
    if isinstance(res, Err):
        out.append(_c("T1", "testigo", "suma n=1024 · x=1/3", "B_aa <= gamma_n·S",
                      res.causa, False, "sin cota"))
        rc = 22 if rc == 0 else rc
    else:
        cf = res.valor
        B_aa = cf.cota_afina
        gamma = (n_t * U_MACH) / (1.0 - n_t * U_MACH)
        S = float(sum(abs(v) for v in vals))
        ref = gamma * S
        acc = 0.0
        for v in vals:
            acc += v
        exacto = Fraction(0)
        for v in vals:
            exacto += Fraction(v)
        err = abs(Fraction(acc) - exacto)
        ok = bool(B_aa <= ref * (1.0 + 1e-12) and err <= Fraction(B_aa))
        if not ok:
            rc = 22 if rc == 0 else rc
        out.append(_c(
            "T1", "testigo", "suma n=1024 · x=1/3",
            "B_aa <= gamma_n·Σ|x| · medido<=B_aa",
            "B_aa={:.6e} · gamma_n·S={:.6e} · medido={:.6e}".format(B_aa, ref, float(err)),
            ok,
            "DENOMINADOR: cota ABSOLUTA de la suma · gamma_n=n·u/(1-n·u) · "
            + "S=SUM|x_i| · bits>={}".format(cf.bits_garantizados_min)))

    # ---- T2 · el motor inline ES el motor de objetos -----------------------
    n_v = 200
    x = FormaAfin.constante(1.0)
    igual = True
    for _ in range(n_v):
        x = x.resta_correlacionada(A, B)
    k2, c2, r2 = _cancelacion_inline(A, B, n_v, 1.0, 0.0)
    igual = (c2 == x.c) and (r2 == x.r)
    if not igual:
        rc = 23 if rc == 0 else rc
    out.append(_c("T2", "consistencia", "200 pasos de Wilkinson: inline vs objetos",
                  "c y r idénticos bit a bit",
                  "c={!r} r={:.6e}".format(x.c, x.r), igual,
                  "el motor inline no es otro motor: se verifica contra el de objetos"))

    return out, rc


# --------------------------------------------------------------------------- #
# 9 · CLI (módulo importable · script autónomo con --self-test / --json)
# --------------------------------------------------------------------------- #

def _imprime_texto(universo: Universo, controles: List[dict], rc: int) -> None:
    print(universo.linea())
    print("DENOMINADOR: cota absoluta por control · unidad=radio dirigido hacia fuera · "
          "motor={}".format(VERSION))
    print("")
    for c in controles:
        marca = "OK " if c["ok"] else "XX "
        print("[{}] {:<11} {:<14} {}".format(c["id"], c["rol"], marca, c["objeto"]))
        print("      esperado: {}".format(c["esperado"]))
        print("      obtenido: {}".format(c["obtenido"]))
        print("      {}".format(c["detalle"]))
    print("")
    print("CONTROLES={} OK={} RC={}".format(
        len(controles), sum(1 for c in controles if c["ok"]), rc))


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="core/bounds.py · analizador estático de cotas duras ({}).".format(VERSION))
    ap.add_argument("--self-test", action="store_true", help="corre el banco de controles")
    ap.add_argument("--json", action="store_true", help="salida JSON del banco")
    ap.add_argument("--control", choices=["P1", "F1", "F1b", "F2", "T1", "T2"],
                    help="corre sólo un control")
    args = ap.parse_args(list(argv) if argv is not None else None)

    an = AnalizadorCFL()
    controles, rc = banco_de_controles(an)
    if args.control:
        controles = [c for c in controles if c["id"] == args.control]
        rc = 0 if all(c["ok"] for c in controles) else 1

    if args.json:
        print(json.dumps({
            "version": VERSION, "huella": HUELLA,
            "universo": {
                "precision_bits": an.universo.precision_bits,
                "u_mach": an.universo.u_mach,
                "modo_objeto": an.universo.modo_objeto,
                "modo_analizador": an.universo.modo_analizador,
                "subnormales": an.universo.subnormales,
                "motor": an.universo.motor,
            },
            "controles": controles,
            "rc": rc,
        }, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        _imprime_texto(an.universo, controles, rc)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
