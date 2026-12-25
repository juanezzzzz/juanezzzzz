"""Dibuja las tarjetas SVG del perfil. Solo usa la biblioteca estándar.

  python scripts/generar.py             dibuja con los datos guardados
  python scripts/generar.py --actualizar trae antes los datos de GitHub (necesita GITHUB_TOKEN)

Los textos se cambian en datos/perfil.json; el resto sale solo.
"""
import datetime as dt
import hashlib
import json
import math
import os
import random
import sys
import urllib.request
from html import escape
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS, SALIDA = RAIZ / "datos", RAIZ / "tarjetas"
leer = lambda n: json.loads((DATOS / n).read_text(encoding="utf-8"))
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'Liberation Mono',monospace"
MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()
CICLO = 20  # segundos que tarda en armarse, quedarse quieto y volver a empezar

TEMAS = {
    "oscuro": dict(texto="#e6edf3", suave="#8d96a0", linea="#30363d", acento="#7B93FF", vacio="#161b22",
                   rampa=["#1b2a66", "#2b45c9", "#4766F5", "#9db0ff"],
                   retrato=["#1a2347", "#22327a", "#2b45c9", "#4766F5", "#7089ff", "#a3b4ff", "#dfe5ff"], neutro="#e6edf3"),
    "claro": dict(texto="#1f2328", suave="#59636e", linea="#d1d9e0", acento="#2b45c9", vacio="#ebedf0",
                  rampa=["#c3ceff", "#8097ff", "#4766F5", "#22389f"],
                  retrato=["#172564", "#22389f", "#2b45c9", "#4766F5", "#7b93ff", "#a9b9ff", "#d3dbff"], neutro="#1f2328"),
}
LETRAS = {
    "J": ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "N": ["10001", "11001", "11001", "10101", "10011", "10011", "10001"],
}


# ---------- piezas ----------
def txt(x, y, s, color, tam=13, peso=400, ancla="start", clase="", extra=""):
    c = f' class="{clase}"' if clase else ""
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{tam}" font-weight="{peso}" text-anchor="{ancla}"{c}{extra}>{s if s.startswith("<tspan") else escape(s)}</text>'


def camino(celdas, lado, color, **attrs):
    d = "".join(f"M{x:g} {y:g}h{lado}v{lado}h-{lado}z" for x, y in celdas)
    a = "".join(f' {k.rstrip("_").replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f'<path fill="{color}" d="{d}"{a}/>'


def svg(w, h, cuerpo, titulo, css=""):
    # El estado base siempre es el dibujo terminado: si algo no anima, igual se lee.
    base = (f"text{{font-family:{MONO}}}"
            ".sale{animation:sale .6s ease-out both}@keyframes sale{from{opacity:0;transform:translateY(6px)}}"
            "@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(titulo)}">'
            f"<title>{escape(titulo)}</title><style>{css}{base}</style>{cuerpo}</svg>\n")


def encabezado(t, nombre, orden, y=16):
    return (camino([(0, y - 10)], 10, t["rampa"][2])
            + txt(18, y, nombre, t["texto"], 14, 700)
            + txt(18 + len(nombre) * 8.6 + 14, y, orden, t["suave"], 12))


def con_cursor(celdas, ruta, clic, semilla):
    """Arma los cuadritos, un cursor los aparta al pasar y luego hace clic: todo explota y se rearma.

    celdas: [(x, y, lado, color)] · ruta: función de 0..1 a (x, y) · clic: (x, y) de la explosión
    En el README nadie puede reaccionar al mouse, así que el recorrido va dibujado.
    """
    azar = random.Random(semilla)
    INICIO, DURA, RADIO, PASOS, CLIC = 22, 32, 50, 150, 59.5
    puntos = [ruta(k / PASOS) for k in range(PASOS + 1)]
    grupos = {}
    for x, y, lado, color in celdas:
        cx, cy = x + lado / 2, y + lado / 2
        d, k = min((math.hypot(cx - px, cy - py), k) for k, (px, py) in enumerate(puntos))
        if d < RADIO:
            px, py = puntos[k]
            arriba = (cy - py) * (puntos[min(k + 1, PASOS)][0] - puntos[max(k - 1, 0)][0]) - (cx - px) * (puntos[min(k + 1, PASOS)][1] - puntos[max(k - 1, 0)][1]) < 0
            clave = ("c", k // 5, arriba, int(d // 17), azar.randrange(2))
            fuerza = (1 - d / RADIO) * 40 + 5
            empuje = ((cx - px) / (d or 1) * fuerza, (cy - py) / (d or 1) * fuerza, k / PASOS)
        else:
            # lejos del recorrido se agrupan por dirección y distancia al clic, para que la explosión sea radial
            ang, lejos = math.atan2(cy - clic[1], cx - clic[0]), math.hypot(cx - clic[0], cy - clic[1])
            clave, empuje = ("s", int((ang + math.pi) * 5), int(lejos // 60), azar.randrange(4)), None
        g = grupos.setdefault(clave, {"cuadros": {}, "empuje": [], "centro": []})
        g["centro"].append((cx, cy))
        g["cuadros"].setdefault((color, lado), []).append((x, y))
        if empuje:
            g["empuje"].append(empuje)
    css, cuerpo = "", ""
    for i, (clave, g) in enumerate(sorted(grupos.items(), key=lambda z: str(z[0]))):
        a, b, ini = azar.randint(-90, 90), azar.randint(-55, 55), azar.random() * 7
        medio = ""
        if g["empuje"]:
            n = len(g["empuje"])
            ex, ey, m = (sum(e[j] for e in g["empuje"]) / n for j in range(3))
            t0, giro = INICIO + m * DURA, azar.randint(-14, 14)
            medio = (f"{t0 - 1.6:.1f}%{{transform:none}}{t0:.1f}%{{transform:translate({ex:.0f}px,{ey:.0f}px)}}"
                     f"{t0 + 2:.1f}%{{transform:translate({ex * .8 + giro:.0f}px,{ey * .8:.0f}px)}}{t0 + 5:.1f}%{{transform:translate({-ex * .1:.1f}px,{-ey * .1:.1f}px)}}{t0 + 6.5:.1f}%{{transform:none}}")
        mx, my = (sum(q[j] for q in g["centro"]) / len(g["centro"]) for j in (0, 1))
        dist = math.hypot(mx - clic[0], my - clic[1]) or 1
        golpe, llega = (30 + 95 * math.exp(-dist / 190)) * azar.uniform(.65, 1.35), CLIC + min(dist / 130, 4)
        bx, by, vuelta = (mx - clic[0]) / dist * golpe + azar.randint(-16, 16), (my - clic[1]) / dist * golpe + azar.randint(-22, 22), azar.randint(-8, 8)
        # se gira sobre el centro del grupo, no sobre la esquina del dibujo
        medio += (f"{llega:.1f}%{{transform:none}}{llega + 1.6:.1f}%{{transform:translate({bx:.0f}px,{by:.0f}px) rotate({vuelta}deg)}}{llega + 3.4:.1f}%{{transform:translate({bx * 1.15:.0f}px,{by * 1.15 + 5:.0f}px) rotate({vuelta * 1.4:.0f}deg)}}"
                  f"{llega + 9:.1f}%{{transform:translate({-bx * .05:.1f}px,{-by * .05:.1f}px)}}{llega + 10.5:.1f}%{{transform:none}}")
        css += (f"@keyframes k{i}{{0%,{ini:.1f}%{{opacity:0;transform:translate({a}px,{b}px)}}{ini + 5:.1f}%{{opacity:1;transform:none}}{medio}"
                f"95%{{opacity:1;transform:none}}100%{{opacity:0;transform:translate({-b}px,{a // 2}px)}}}}.k{i}{{animation:k{i} {CICLO}s ease-out infinite;transform-origin:{mx:.0f}px {my:.0f}px}}")
        cuerpo += f'<g class="k{i}">' + "".join(camino(c, lado, col) for (col, lado), c in g["cuadros"].items()) + "</g>"
    # el cursor
    pasos = "".join(f"{INICIO + k / 24 * DURA:.1f}%{{opacity:1;transform:translate({ruta(k / 24)[0]:.0f}px,{ruta(k / 24)[1]:.0f}px)}}" for k in range(25))
    x0, y0 = ruta(0)
    x1, y1 = ruta(1)
    ido = f"translate({clic[0]}px,{clic[1]}px)"
    css += (f"@keyframes raton{{0%,{INICIO - .5}%{{opacity:0;transform:translate({x0:.0f}px,{y0:.0f}px)}}{pasos}"
            f"{CLIC - 1.5:.1f}%{{opacity:1;transform:{ido}}}{CLIC}%{{opacity:1;transform:{ido} scale(.75)}}{CLIC + .7:.1f}%,{CLIC + 9:.1f}%{{opacity:1;transform:{ido}}}{CLIC + 10:.1f}%,100%{{opacity:0;transform:{ido}}}}}"
            f".raton{{animation:raton {CICLO}s linear infinite}}"
            f"@keyframes onda{{0%,{CLIC}%{{opacity:0;transform:{ido} scale(0)}}{CLIC + .3:.1f}%{{opacity:.9}}{CLIC + 5:.1f}%,100%{{opacity:0;transform:{ido} scale(1)}}}}.onda{{animation:onda {CICLO}s ease-out infinite}}")
    # el glitch: tres filtros distintos que se turnan durante medio segundo, dos veces
    css += "@keyframes falla{" + "".join(f"{a}%,{b}%{{filter:{f}}}" for a, b, f in (
        (0, 79.9, "none"), (80, 80.5, "url(#f1)"), (80.6, 81.1, "url(#f2)"), (81.2, 81.6, "none"), (81.7, 82.4, "url(#f3)"), (82.5, 89.9, "none"),
        (90, 90.4, "url(#f2)"), (90.5, 91, "url(#f1)"), (91.1, 100, "none"))) + f"}}.falla{{animation:falla {CICLO}s step-end infinite}}"
    filtros = "".join(
        f'<filter id="f{i}" x="-10%" y="-5%" width="120%" height="110%"><feTurbulence type="fractalNoise" baseFrequency="0 {fr}" numOctaves="1" seed="{sem}" result="r"/>'
        f'<feDisplacementMap in="SourceGraphic" in2="r" scale="{esc}" xChannelSelector="R" yChannelSelector="A" result="d"/>'
        f'<feOffset in="d" dx="{-dx}" result="i"/><feFlood flood-color="#ff3df0"/><feComposite in2="i" operator="in" result="m"/>'
        f'<feOffset in="d" dx="{dx}" result="j"/><feFlood flood-color="#19e3ff"/><feComposite in2="j" operator="in" result="c"/>'
        f'<feMerge><feMergeNode in="m"/><feMergeNode in="c"/><feMergeNode in="d"/></feMerge></filter>'
        for i, fr, sem, esc, dx in ((1, .03, 3, 90, 5), (2, .09, 8, 60, -7), (3, .018, 21, 150, 9)))
    flecha = ["1", "11", "121", "1221", "12221", "122221", "1222221", "12221111", "121221", "11 1221", "1  1221", "    11"]
    mouse = "".join(f'<rect x="{c * 2.4:.1f}" y="{f * 2.4:.1f}" width="2.5" height="2.5" fill="{"#0d1117" if v == "1" else "#ffffff"}"/>' for f, fila in enumerate(flecha) for c, v in enumerate(fila) if v != " ")
    return f'<defs>{filtros}</defs><g class="falla">{cuerpo}</g><g class="onda" opacity="0"><rect x="-260" y="-260" width="520" height="520" fill="none" stroke="#7b93ff" stroke-width="5"/></g><g class="raton" opacity="0">{mouse}</g>', css


# ---------- tarjetas ----------
def portada(t, movil, p):
    paso = 3.7 if not movil else 3.6
    retrato = leer("retrato.json")
    ox, oy = (0, 0) if not movil else (68, 0)
    por_color = {}
    for f, fila in enumerate(retrato):
        for c, n in enumerate(fila):
            if n != "0":
                por_color.setdefault(t["retrato"][int(n) - 1], []).append((round(ox + c * paso, 1), round(oy + f * paso, 1)))
    celdas = [(x, y, round(paso - .6, 1), col) for col, c in por_color.items() for x, y in c]
    pl = 20 if not movil else 15
    nx, ny = (324, 56) if not movil else (22, 352)
    azar = random.Random(7)
    for i, letra in enumerate(p["nombre_cuadros"]):
        for f, fila in enumerate(LETRAS[letra]):
            for c, b in enumerate(fila):
                if b == "1":
                    # cada cuadro grande son 4 pequeños, para que al apartarse se rompa
                    col, m = azar.choice(t["rampa"][1:3] + [t["rampa"][2]] * 2), (pl - 3) / 2
                    celdas += [(round(nx + (i * 6 + c) * pl + u * m, 1), round(ny + f * pl + v * m, 1), m, col) for u in (0, 1) for v in (0, 1)]
    if not movil:
        ruta = lambda q: (-24 + q * 850, 142 + 64 * math.sin(q * math.pi * 3.2 + .5))
    else:
        ruta = lambda q: (200 + 135 * math.sin(q * math.pi * 3.4), 20 + q * 440)
    dibujo, css1 = con_cursor(celdas, ruta, (300, 165) if not movil else (200, 300), 1)
    y = ny + 7 * pl + (30 if not movil else 32)
    tx, cuerpo = (nx, "") if not movil else (22, "")
    lineas = [(p["nombre"], t["texto"], 17, 700)] + [(l, t["texto"], 13.5, 400) for l in (p["lineas"] if not movil else p["lineas_movil"])] + [(p["lugar"], t["suave"], 12.5, 400)]
    for k, (l, col, tam, peso) in enumerate(lineas):
        if k == len(lineas) - 1:
            cuerpo += camino([(tx, y - 9)], 8, t["rampa"][2])
        cuerpo += txt(tx + (16 if k == len(lineas) - 1 else 0), y, l, col, tam, peso, clase="sale", extra=f' style="animation-delay:{1.2 + k * .15:.2f}s"')
        y += 24
    w, h = (846, 344) if not movil else (400, int(y - 6))
    return svg(w, h, dibujo + cuerpo, f'{p["nombre"]}. {" ".join(p["lineas"])} {p["lugar"]}', css1)


def historia(t, movil, p):
    filas, cuerpo, y = p["historia"], encabezado(t, "sobre mí", "git log --graph"), 46
    paso = 30 if not movil else 46
    fin = y + paso * (len(filas) - 1)
    cuerpo += f'<path d="M5 {y - 4}V{fin - 4}" stroke="{t["rampa"][1]}" stroke-width="2" pathLength="1" stroke-dasharray="1" style="animation:traza 2s ease-out both"/>'
    for i, f in enumerate(filas):
        sha = hashlib.sha1(f["texto"].encode()).hexdigest()[:7]
        d = f' style="animation-delay:{.25 + i * .22:.2f}s"'
        cuerpo += f'<g class="sale"{d}>' + camino([(0, y - 9)], 10, t["rampa"][3] if i == 0 else t["rampa"][2])
        cabeza = f'<tspan fill="{t["acento"]}" font-weight="700">(HEAD -&gt; main) </tspan>' if i == 0 else ""
        if not movil:
            cuerpo += txt(24, y, sha, t["suave"], 12.5)
            cuerpo += txt(88, y, f'<tspan>{cabeza}</tspan><tspan>{escape(f["texto"])}</tspan>', t["texto"], 13)
            cuerpo += txt(846, y, f["fecha"], t["suave"], 12, ancla="end")
        else:
            cuerpo += txt(24, y, f'<tspan fill="{t["suave"]}">{sha} · {escape(f["fecha"])}</tspan>', t["suave"], 12)
            cuerpo += txt(24, y + 18, f["corto"], t["texto"], 12.5)
        cuerpo += "</g>"
        y += paso
    w, h = (846, fin + 14) if not movil else (400, fin + 32)
    return svg(w, h, cuerpo, "Sobre mí: " + "; ".join(f'{f["fecha"]}, {f["texto"]}' for f in filas), "@keyframes traza{from{stroke-dashoffset:1}}")


def herramientas(t, movil, p):
    iconos = leer("iconos.json")
    cols = 8 if not movil else 4
    ancho = (846 if not movil else 400) / cols
    cuerpo = encabezado(t, "herramientas", "ls ~/stack")
    for i, (n, (hexa, d)) in enumerate(iconos.items()):
        cx, y = ancho * (i % cols + .5), 42 + (i // cols) * 74
        r, g, b = (int(hexa[k:k + 2], 16) for k in (0, 2, 4))
        luz = .299 * r + .587 * g + .114 * b
        oscuro = t is TEMAS["oscuro"]
        color = t["neutro"] if (oscuro and luz < 45) else ("#a08a00" if not oscuro and luz > 200 else "#" + hexa)
        if oscuro and 45 <= luz < 95:
            color = "#" + "".join(f"{int(v + (255 - v) * .35):02x}" for v in (r, g, b))
        cuerpo += (f'<g class="sale" style="animation-delay:{.1 + i * .06:.2f}s"><g transform="translate({cx - 15:.1f} {y}) scale(1.25)"><path fill="{color}" d="{d}"/></g>'
                   + txt(f"{cx:.1f}", y + 50, n, t["suave"], 12, ancla="middle") + "</g>")
    w = 846 if not movil else 400
    return svg(w, 42 + -(-len(iconos) // cols) * 74 - 14, cuerpo, "Herramientas: " + ", ".join(iconos))


def meses_y_lenguajes(t, movil, p, a):
    por_mes = {}
    for f, n in a["dias"]:
        por_mes[f[:7]] = por_mes.get(f[:7], 0) + n
    meses = sorted(por_mes.items())[-12:]
    tope = max(max(n for _, n in meses), 1)
    lado, sep, alto = (9, 11, 14) if not movil else (7, 8.5, 14)
    unidad = max(1, -(-tope // (alto * 3)))
    base, hueco = 40 + alto * sep, (48 if not movil else 33)
    cuerpo = encabezado(t, "por mes", f"1 cuadro = {unidad} contribuciones")
    css = ""
    for i, (m, n) in enumerate(meses):
        x, k = i * hueco, -(-n // unidad)
        niveles = {}
        for q in range(max(k, 0)):
            fila = q // 3
            niveles.setdefault(t["rampa"][min(3, fila * 4 // alto)], []).append((round(x + (q % 3) * sep, 1), round(base - (fila + 1) * sep, 1)))
        if k == 0:
            niveles[t["vacio"]] = [(round(x + q * sep, 1), round(base - sep, 1)) for q in range(3)]
        ini = i * .7
        css += f"@keyframes m{i}{{0%,{ini:.1f}%{{clip-path:inset(100% 0 0 0)}}{ini + 7:.1f}%,96%{{clip-path:inset(0)}}100%{{clip-path:inset(100% 0 0 0)}}}}.m{i}{{animation:m{i} {CICLO}s ease-out infinite}}"
        cuerpo += f'<g class="m{i}">' + "".join(camino(c, lado, col) for col, c in niveles.items()) + "</g>"
        cx = x + sep * 1.5 - 1
        cuerpo += txt(f"{cx:.1f}", base + 18, MESES[int(m[5:]) - 1], t["suave"], 11, ancla="middle")
        if n:
            cuerpo += txt(f"{cx:.1f}", round(base - (-(-k // 3)) * sep - 6, 1), str(n), t["texto"], 11, 700, "middle")
    # lenguajes: 100 cuadros, 1 por cada 1 %
    leng = sorted(a["lenguajes"].items(), key=lambda z: -z[1])
    total = sum(n for _, n in leng) or 1
    top = leng[:4]
    partes = [[n, v * 100 / total] for n, v in top] + ([["Otros", sum(v for _, v in leng[4:]) * 100 / total]] if leng[4:] else [])
    enteros = [int(v) for _, v in partes]
    for i in sorted(range(len(partes)), key=lambda i: enteros[i] - partes[i][1])[:100 - sum(enteros)]:
        enteros[i] += 1
    colores = [t["rampa"][2], t["rampa"][3], t["rampa"][1], t["rampa"][0], t["suave"]]
    lx, ly = (590, 0) if not movil else (0, base + 44)
    cuerpo += f'<g transform="translate({lx} {ly})">' + encabezado(t, "lenguajes", "repos públicos")
    q = 0
    for i, (parte, n) in enumerate(zip(partes, enteros)):
        celdas = [((q + j) // 10 * 12, 34 + 9 * 12 - (q + j) % 10 * 12) for j in range(n)]
        q += n
        if n:
            cuerpo += camino(celdas, 10, colores[i], class_="sale", style=f"animation-delay:{.3 + i * .25:.2f}s")
        cuerpo += camino([(136, 38 + i * 24)], 9, colores[i]) + txt(152, 47 + i * 24, parte[0], t["texto"], 12) + txt(256, 47 + i * 24, f"{n} %", t["suave"], 12, ancla="end")
    cuerpo += "</g>"
    w, h = (846, base + 26) if not movil else (400, ly + 162)
    return svg(w, h, cuerpo, "Contribuciones por mes: " + ", ".join(f"{MESES[int(m[5:]) - 1]} {n}" for m, n in meses) + ". Lenguajes en repos públicos: " + ", ".join(f"{x[0]} {n} %" for x, n in zip(partes, enteros)), css)


def rachas(dias):
    mejor = actual = 0
    for _, n in dias:
        actual = actual + 1 if n else 0
        mejor = max(mejor, actual)
    if dias and not dias[-1][1]:  # el día de hoy todavía puede estar en cero
        actual = 0
        for _, n in reversed(dias[:-1]):
            if not n:
                break
            actual += 1
    return actual, mejor


def actividad(t, movil, p, a):
    dias = [(dt.date.fromisoformat(f), n) for f, n in a["dias"]]
    actual, mejor = rachas(dias)
    con = sorted(n for _, n in dias if n) or [1]
    cortes = [con[len(con) * k // 4] for k in (1, 2, 3)]
    nivel = lambda n: 0 if n == 0 else 1 + sum(n > c for c in cortes)
    domingo = lambda d: d - dt.timedelta((d.weekday() + 1) % 7)
    semanas = sorted({domingo(d) for d, _ in dias})[-(53 if not movil else 27):]
    paso, ox = (12, 28) if not movil else (13.7, 28)
    cuerpo, css = encabezado(t, "actividad", "el último año" if not movil else "los últimos 6 meses"), ""
    mes_previo, x_previo = None, -99
    for i, s in enumerate(semanas):
        x = round(ox + i * paso, 1)
        if s.month != mes_previo and x - x_previo > 28:
            cuerpo += txt(x, 38, MESES[s.month - 1], t["suave"], 11)
            x_previo = x
        mes_previo = s.month
        por = {}
        for d, n in dias:
            if domingo(d) == s:
                k = nivel(n)
                por.setdefault(t["vacio"] if k == 0 else t["rampa"][k - 1], []).append((x, round(46 + (d - s).days * paso, 1)))
        ini = i / len(semanas) * 14
        cuerpo += f'<g style="animation:ola {CICLO}s {ini / 100 * CICLO:.2f}s ease-in-out infinite backwards">' + "".join(camino(c, round(paso - 2, 1), col) for col, c in por.items()) + "</g>"
    css = "@keyframes ola{0%{opacity:0;transform:translateY(-8px)}4%,82%{opacity:1;transform:none}85%{opacity:.25}90%,100%{opacity:1}}"
    for k, d in ((1, "lun"), (3, "mié"), (5, "vie")):
        cuerpo += txt(0, round(46 + k * paso + paso * .72, 1), d, t["suave"], 11)
    fmt = lambda n: f"{n:,}".replace(",", ".")
    datos = [(fmt(a["total"]), "contribuciones"), (f"{actual} días" if actual != 1 else "1 día", "racha actual"), (f"{mejor} días", "mejor racha")]
    for i, (n, e) in enumerate(datos):
        if not movil:
            x, y = 846, 58 + i * 36
            cuerpo += txt(x, y, n, t["texto"] if i else t["acento"], 17, 700, "end") + txt(x, y + 14, e, t["suave"], 11, ancla="end")
        else:
            x, y = [0, 200, 400][i], 46 + 7 * paso + 26
            anc = ["start", "middle", "end"][i]
            cuerpo += txt(x, round(y, 1), n, t["texto"] if i else t["acento"], 17, 700, anc) + txt(x, round(y + 16, 1), e, t["suave"], 11.5, ancla=anc)
    w, h = (846, 150) if not movil else (400, int(46 + 7 * paso + 50))
    return svg(w, h, cuerpo, f"{fmt(a['total'])} contribuciones en el último año, racha actual de {actual} días y mejor racha de {mejor} días", css)


# 12 x 12 cuadritos; el número es el tono, de 1 (oscuro) a 4 (claro)
DIBUJOS = {
    "agroia": ["............", ".....4......", "....434..33.", ".33.434.332.", ".233.4.332..", "..2333332...", "....232.....", ".....2......", ".....2......", "..2222222...", ".111111111..", "............"],
    "baquiano": ["............", "............", "....3333....", "...333333...", "...333333...", "...444444...", ".2233333322.", "222222222222", ".1222222221.", "...111111...", "............", "............"],
    "runfest": ["............", "..33....33..", ".3443..3333.", ".34333333332", ".33334333332", ".33343433322", "4443.3.44444", "..333.33322.", "...3333322..", "....33322...", ".....222....", "............"],
    "gamerzone": ["............", "............", "..33....33..", ".3333333333.", "333433333433", "334443343343", "333433333433", "333333333333", "2333....3332", "222......222", ".2........2.", "............"],
    "papeleria": ["..333333....", "..3333343...", "..33333444..", "..322223333.", "..33333333..", "..32222223..", "..33333333..", "..32222223..", "..33333333..", "..32222333..", "..33333333..", "..22222222.."],
    "jos": ["............", "222222222222", "242424222222", "333333333333", "3..........3", "3.4........3", "3..4.......3", "3.4..444...3", "3..........3", "3..........3", "333333333333", "............"],
    "zona-segura": ["............", "............", "....3443....", "...334433...", "..33344333..", ".3333443333.", ".3333443333.", ".3333333333.", "222222222222", "111111111111", "............", "............"],
}


def proyecto(t, q, movil):
    w, h = (846, 92) if not movil else (400, 146)
    paso = 4.6 if not movil else 3.6
    c = f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="6" fill="none" stroke="{t["linea"]}"/>'
    # el dibujo se arma fila por fila
    ix, iy = (18, 18) if not movil else (14, 14)
    for f, fila in enumerate(DIBUJOS[q["id"]]):
        por = {}
        for k, v in enumerate(fila):
            if v != ".":
                por.setdefault(t["rampa"][int(v) - 1], []).append((round(ix + k * paso, 1), round(iy + f * paso, 1)))
        c += f'<g style="animation:cae .5s {(11 - f) * .06:.2f}s ease-out both">' + "".join(camino(z, round(paso - .7, 1), col) for col, z in por.items()) + "</g>"
    x = 92 if not movil else 70
    c += '<g class="sale" style="animation-delay:.3s">' + txt(x, 30 if not movil else 28, q["nombre"], t["acento"], 16, 700)
    con = " · ".join(q["con"])
    parte = f'<tspan fill="{t["suave"]}">mi parte: </tspan><tspan font-weight="700">{escape(q["parte"])}</tspan>'
    if not movil:
        c += txt(w - 18, 30, q["sello"], t["texto"], 12, 700, "end")
        c += txt(x, 53, " ".join(q["texto"]), t["texto"], 13) + txt(x, 76, parte, t["texto"], 12) + txt(w - 18, 76, con, t["suave"], 12, ancla="end")
    else:
        c += txt(x, 47, q["sello"], t["texto"], 12, 700)
        for k, l in enumerate(q["texto"]):
            c += txt(14, 76 + k * 18, l, t["texto"], 12.5)
        c += txt(14, 117, parte, t["texto"], 12) + txt(14, 133, con, t["suave"], 11.5)
    return svg(w, h, c + "</g>", f'{q["nombre"]}, {q["sello"]}: {" ".join(q["texto"])} Mi parte: {q["parte"]}', "@keyframes cae{from{opacity:0;transform:translateY(-14px)}}")


def contacto(t, q):
    w, h = q.get("ancho", 160), 46
    c = (f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="6" fill="none" stroke="{t["linea"]}"/>'
         + camino([(16, 18)], 10, t["rampa"][2]) + txt(36, 28, q["nombre"], t["texto"], 14, 700) + txt(w - 16, 28, "→", t["acento"], 14, 700, "end"))
    return svg(w, h, c, q["nombre"])


def cierre(t, movil, p):
    w = 846 if not movil else 400
    n = (w - 2) // 12
    c = txt(0, 16, f'<tspan fill="{t["acento"]}" font-weight="700">$</tspan><tspan font-weight="700"> git push origin main</tspan>', t["texto"], 13)
    c += txt(0, 38, p["cierre"], t["suave"], 12.5)
    c += "".join(camino([(k * 12, 52)], 10, t["rampa"][min(3, k * 4 // n)], style=f"animation:prende {CICLO}s {k * 2.2 / n:.2f}s infinite backwards") for k in range(n))
    return svg(w, 64, c, p["cierre"], "@keyframes prende{0%{opacity:0}2%,94%{opacity:1}100%{opacity:0}}")


# ---------- datos ----------
def pedir(url, token, cuerpo=None):
    r = urllib.request.Request(url, data=json.dumps(cuerpo).encode() if cuerpo else None,
                               headers={"Authorization": f"Bearer {token}", "User-Agent": "perfil", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(r, timeout=30) as f:
        return json.load(f)


def actualizar(usuario):
    token = os.environ["GITHUB_TOKEN"]
    consulta = "query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"
    r = pedir("https://api.github.com/graphql", token, {"query": consulta, "variables": {"u": usuario}})
    if r.get("errors"):
        raise SystemExit(f"GitHub no devolvió la actividad: {r['errors']}")
    cal = r["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    lenguajes = {}
    for repo in pedir(f"https://api.github.com/users/{usuario}/repos?per_page=100&type=owner", token):
        if repo["fork"] or repo["name"] == usuario:
            continue
        for n, b in pedir(repo["languages_url"], token).items():
            lenguajes[n] = lenguajes.get(n, 0) + b
    datos = {"actualizado": dt.date.today().isoformat(), "total": cal["totalContributions"],
             "dias": [[d["date"], d["contributionCount"]] for s in cal["weeks"] for d in s["contributionDays"]], "lenguajes": lenguajes}
    (DATOS / "actividad.json").write_text(json.dumps(datos), encoding="utf-8")


def main():
    p = leer("perfil.json")
    if "--actualizar" in sys.argv:
        actualizar(p["usuario"])
    a = leer("actividad.json")
    SALIDA.mkdir(exist_ok=True)
    guardar = lambda n, s: (SALIDA / f"{n}.svg").write_text(s, encoding="utf-8", newline="\n")
    for tema, t in TEMAS.items():
        for movil in (False, True):
            f = f"{tema}-movil" if movil else tema
            guardar(f"portada-{f}", portada(t, movil, p))
            guardar(f"historia-{f}", historia(t, movil, p))
            guardar(f"herramientas-{f}", herramientas(t, movil, p))
            guardar(f"meses-{f}", meses_y_lenguajes(t, movil, p, a))
            guardar(f"actividad-{f}", actividad(t, movil, p, a))
            guardar(f"cierre-{f}", cierre(t, movil, p))
        for q in p["proyectos"]:
            guardar(f"proyecto-{q['id']}-{tema}", proyecto(t, q, False))
            guardar(f"proyecto-{q['id']}-{tema}-movil", proyecto(t, q, True))
        for q in p["contacto"] + [p["interactivo"]]:
            guardar(f"contacto-{q['id']}-{tema}", contacto(t, q))
        for g in p["grupos"]:
            guardar(f"grupo-{g['id']}-{tema}", svg(332, 24, encabezado(t, g["nombre"], g["orden"]), f'Proyectos: {g["nombre"]}'))
    # datos de la página interactiva (docs/index.html)
    web = {"retrato": leer("retrato.json"), "dias": a["dias"], "total": a["total"], **{k: p[k] for k in ("nombre", "lineas", "lugar", "proyectos")}}
    (RAIZ / "docs" / "datos.js").write_text("window.DATOS = " + json.dumps(web, ensure_ascii=False) + ";\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
