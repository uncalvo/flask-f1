from flask import Flask, render_template, request, jsonify, session
import random, datetime, json
from f1_data import (
    RAW_F1, RAW_F2, RAW_F3,
    GP_RESULTS, F1_CIRCUITS, F1_EVENTS,
    CONSTRUCTOR_CATS, ALL_CONSTRUCTORS,
    _CHAIN_GRAPH, _CHAIN_TEAM_GRAPH,
)
from collections import deque

app = Flask(__name__)
app.secret_key = "f1gamecenter2025secret"

# ── Helpers ──────────────────────────────────────────────────────────────
def daily_seed():
    return int(datetime.date.today().strftime("%Y%m%d"))

def today_str():
    return datetime.date.today().isoformat()

# Lista de pilotos para autocomplete
ALL_F1_NAMES   = sorted(n.title() for n in RAW_F1)
ALL_F2_NAMES   = sorted(n.title() for n in RAW_F2)
ALL_F3_NAMES   = sorted(n.title() for n in RAW_F3)
ALL_MIXED      = sorted(set(ALL_F1_NAMES + ALL_F2_NAMES + ALL_F3_NAMES))
ALL_GP_DRIVERS = sorted(set(
    d.strip().title()
    for yr in GP_RESULTS.values()
    for res in yr.values()
    for d in res
))

GAMES_META = [
    dict(key="grid",       icon="🔲", name="Grid Challenge",      url="/grid",       desc="Piloto que cumple fila y columna"),
    dict(key="podium",     icon="🏆", name="Podium Challenge",     url="/podium",     desc="Adiviná el Top 10 de un GP"),
    dict(key="duelo",      icon="⚔️", name="Duelo de Pilotos",    url="/duelo",      desc="¿Quién tiene más victorias?"),
    dict(key="constructor",icon="🏗️", name="Constructor",         url="/constructor",desc="Adiviná la escudería"),
    dict(key="timeline",   icon="📅", name="Línea de Tiempo",      url="/timeline",   desc="Ordená eventos cronológicamente"),
    dict(key="misterioso", icon="🕵️", name="Piloto Misterioso",   url="/misterioso", desc="Pistas progresivas"),
    dict(key="cadena",     icon="🔗", name="Cadena de Pilotos",    url="/cadena",     desc="Conectá pilotos por equipos"),
    dict(key="stats",      icon="📊", name="Stats Extremas",       url="/stats",      desc="Verdadero o Falso"),
    dict(key="vuelta",     icon="⏱️", name="Adivina la Vuelta",   url="/vuelta",     desc="Adiviná el tiempo de qualy"),
    dict(key="wordle",     icon="🧩", name="F1 Wordle",            url="/wordle",     desc="Adiviná el apellido"),
    dict(key="puntos",     icon="🔢", name="¿Cuántos Puntos?",     url="/puntos",     desc="Puntos del piloto ese año"),
    dict(key="circuito",   icon="🗺️", name="¿En qué Circuito?",   url="/circuito",   desc="Identificá el circuito"),
]
GAME_KEYS = [g["key"] for g in GAMES_META]

# ── Home ──────────────────────────────────────────────────────────────────
@app.route("/")
def home():
    return render_template("home.html", games=GAMES_META, game_keys=GAME_KEYS)

# ══════════════════════════════════════════════════════════════════════════
#  GRID CHALLENGE
# ══════════════════════════════════════════════════════════════════════════
def _get_raw(series):
    if series == "f1": return RAW_F1
    if series == "f2": return RAW_F2
    return RAW_F3

def _make_grid_cats(raw):
    teams, nations = {}, {}
    for name, data in raw.items():
        for team in data[0]: teams.setdefault(team, set()).add(name)
        nations.setdefault(data[1], set()).add(name)
    cats = []
    for team, pilots in teams.items():
        if len(pilots) >= 3:
            cats.append({"label": f"Pilotó para {team.title()}", "type": "team", "val": team})
    for nat, pilots in nations.items():
        if len(pilots) >= 3:
            cats.append({"label": f"Nac: {nat.title()}", "type": "nat", "val": nat})
    cats.append({"label": "≥1 victoria",  "type": "wins",    "val": 1})
    cats.append({"label": "≥5 victorias", "type": "wins",    "val": 5})
    cats.append({"label": "Fue campeón",  "type": "champ",   "val": True})
    return cats

def _check_cell(name, rcat, ccat, raw):
    def check(cat, n):
        d = raw.get(n)
        if not d: return False
        if cat["type"] == "team":  return cat["val"] in d[0]
        if cat["type"] == "nat":   return d[1] == cat["val"]
        if cat["type"] == "wins":  return d[2] >= cat["val"]
        if cat["type"] == "champ": return bool(d[4])
        return False
    return check(rcat, name) and check(ccat, name)

def _build_grid_data(raw, size=3):
    cats = _make_grid_cats(raw)
    names = list(raw.keys())
    for _ in range(500):
        cols = random.sample(cats, size)
        rows = random.sample([c for c in cats if c not in cols], size)
        answers = {}
        valid = True
        for r, rcat in enumerate(rows):
            for c, ccat in enumerate(cols):
                sol = [n for n in names if _check_cell(n, rcat, ccat, raw)]
                if not sol: valid = False; break
                answers[f"{r},{c}"] = sol
            if not valid: break
        if valid:
            return [{"label": c["label"]} for c in cols], \
                   [{"label": c["label"]} for c in rows], \
                   answers, cols, rows
    return None, None, None, None, None

@app.route("/grid")
def grid():
    drivers = {"f1": ALL_F1_NAMES, "f2": ALL_F2_NAMES, "f3": ALL_F3_NAMES}
    return render_template("games/grid.html", drivers_json=json.dumps(drivers))

@app.route("/api/grid/new", methods=["POST"])
def api_grid_new():
    data   = request.json or {}
    series = data.get("series", "f1")
    diff   = data.get("diff", "medio")
    raw    = _get_raw(series)
    size   = 4 if diff in ["dificil","experto"] else 3
    col_cats, row_cats, answers, cols, rows = _build_grid_data(raw, size)
    if not col_cats:
        return jsonify({"error": "No se pudo generar la grilla"}), 500
    session["grid_answers"] = answers
    session["grid_cols"]    = cols
    session["grid_rows"]    = rows
    session["grid_raw"]     = series
    return jsonify({"cols": col_cats, "rows": row_cats, "size": size})

@app.route("/api/grid/check", methods=["POST"])
def api_grid_check():
    data  = request.json or {}
    r, c  = data.get("r"), data.get("c")
    guess = data.get("guess","").strip().lower()
    answers = session.get("grid_answers", {})
    key   = f"{r},{c}"
    sol   = answers.get(key, [])
    correct = guess in [x.lower() for x in sol]
    return jsonify({"correct": correct})

# ══════════════════════════════════════════════════════════════════════════
#  PODIUM CHALLENGE
# ══════════════════════════════════════════════════════════════════════════
def _pick_daily_race():
    rng = random.Random(daily_seed())
    all_races = sorted([(yr, gp) for yr, gps in GP_RESULTS.items()
                        for gp, res in gps.items() if len(res) >= 10])
    return rng.choice(all_races)

@app.route("/podium")
def podium():
    years = sorted(GP_RESULTS.keys(), reverse=True)
    return render_template("games/podium.html",
                           years=years,
                           all_drivers=ALL_GP_DRIVERS)

@app.route("/api/podium/race")
def api_podium_race():
    yr   = request.args.get("year", type=int)
    gp   = request.args.get("gp", "")
    daily = request.args.get("daily") == "1"
    if daily:
        yr, gp = _pick_daily_race()
    gps_for_yr = list(GP_RESULTS.get(yr, {}).keys())
    if not gp and gps_for_yr:
        gp = gps_for_yr[0]
    return jsonify({"year": yr, "gp": gp,
                    "gps": list(GP_RESULTS.get(yr, {}).keys())})

@app.route("/api/podium/check", methods=["POST"])
def api_podium_check():
    data    = request.json or {}
    yr, gp  = data.get("year"), data.get("gp")
    guesses = [g.strip().lower() for g in data.get("guesses", [])]
    answer  = [d.lower() for d in GP_RESULTS.get(yr, {}).get(gp, [])[:10]]
    results = []
    for i, (g, a) in enumerate(zip(guesses, answer)):
        if g == a:           results.append("green")
        elif g in answer:    results.append("yellow")
        else:                results.append("gray")
    correct_pos = sum(1 for r in results if r == "green")
    correct_any = sum(1 for r in results if r in ("green","yellow"))
    pts = correct_pos * 100 + (correct_any - correct_pos) * 20
    return jsonify({"results": results, "answer": answer,
                    "correct_pos": correct_pos, "pts": pts})

# ══════════════════════════════════════════════════════════════════════════
#  DUELO DE PILOTOS
# ══════════════════════════════════════════════════════════════════════════
DUEL_STATS = ["victorias", "podios", "campeonatos"]

def _duel_val(name, stat):
    d = RAW_F1.get(name)
    if not d: return 0
    if stat == "victorias":   return d[2]
    if stat == "podios":      return d[3]
    if stat == "campeonatos": return 1 if d[4] else 0
    return 0

@app.route("/duelo")
def duelo():
    return render_template("games/duelo.html")

@app.route("/api/duelo/next")
def api_duelo_next():
    pool = [n for n, d in RAW_F1.items() if d[2] > 0 or d[3] > 0 or d[4]]
    stat = random.choice(DUEL_STATS)
    for _ in range(200):
        a, b = random.sample(pool, 2)
        va, vb = _duel_val(a, stat), _duel_val(b, stat)
        if va != vb:
            return jsonify({"a": a.title(), "b": b.title(),
                            "stat": stat,
                            "stat_label": {"victorias":"victorias en F1",
                                           "podios":"podios en F1",
                                           "campeonatos":"campeonatos del mundo"}[stat]})
    a, b = random.sample(pool, 2)
    return jsonify({"a": a.title(), "b": b.title(), "stat": stat, "stat_label": stat})

@app.route("/api/duelo/check", methods=["POST"])
def api_duelo_check():
    data   = request.json or {}
    a, b   = data["a"].lower(), data["b"].lower()
    choice = data["choice"]
    stat   = data["stat"]
    va, vb = _duel_val(a, stat), _duel_val(b, stat)
    correct = (choice == "a" and va > vb) or (choice == "b" and vb > va)
    return jsonify({"correct": correct, "va": va, "vb": vb})

# ══════════════════════════════════════════════════════════════════════════
#  CONSTRUCTOR CHALLENGE
# ══════════════════════════════════════════════════════════════════════════
def _build_constructor_grid():
    for _ in range(500):
        cols = random.sample(CONSTRUCTOR_CATS, 3)
        rows = random.sample([c for c in CONSTRUCTOR_CATS if c not in cols], 3)
        answers = {}
        valid = True
        for r, rcat in enumerate(rows):
            for c, ccat in enumerate(cols):
                sol = [t for t in ALL_CONSTRUCTORS if ccat["check"](t) and rcat["check"](t)]
                if not sol: valid = False; break
                answers[f"{r},{c}"] = sol
            if not valid: break
        if valid:
            return [{"label": c["label"]} for c in cols], \
                   [{"label": c["label"]} for c in rows], \
                   answers
    return None, None, None

@app.route("/constructor")
def constructor():
    return render_template("games/constructor.html",
                           all_constructors=[t.title() for t in ALL_CONSTRUCTORS])

@app.route("/api/constructor/new")
def api_constructor_new():
    cols, rows, answers = _build_constructor_grid()
    if not cols:
        return jsonify({"error": "Error"}), 500
    session["ctr_answers"] = answers
    return jsonify({"cols": cols, "rows": rows})

@app.route("/api/constructor/check", methods=["POST"])
def api_constructor_check():
    data  = request.json or {}
    r, c  = data.get("r"), data.get("c")
    guess = data.get("guess","").strip().lower()
    answers = session.get("ctr_answers", {})
    sol   = answers.get(f"{r},{c}", [])
    correct = guess in [x.lower() for x in sol]
    example = sol[0].title() if sol else ""
    return jsonify({"correct": correct, "example": example})

# ══════════════════════════════════════════════════════════════════════════
#  LÍNEA DE TIEMPO
# ══════════════════════════════════════════════════════════════════════════
CAT_ICONS = {"debut":"🏁","victoria":"🏆","reglamento":"📋","record":"📊","tragedia":"🖤","equipo":"🏗️"}

@app.route("/timeline")
def timeline():
    return render_template("games/timeline.html")

@app.route("/api/timeline/next")
def api_timeline_next():
    n    = int(request.args.get("n", 5))
    used = session.get("tl_used", [])
    pool = [i for i in range(len(F1_EVENTS)) if i not in used]
    if len(pool) < n:
        used = []; pool = list(range(len(F1_EVENTS)))
        session["tl_used"] = []
    chosen = random.sample(pool, n)
    used.extend(chosen)
    session["tl_used"] = used
    events  = [F1_EVENTS[i] for i in chosen]
    correct = sorted(events, key=lambda x: x[0])
    shuffled = events[:]
    random.shuffle(shuffled)
    return jsonify({
        "events":  [{"year": e[0], "text": e[1],
                     "icon": CAT_ICONS.get(e[2] if len(e)>2 else "", "📌")} for e in shuffled],
        "correct": [{"year": e[0], "text": e[1]} for e in correct],
    })

@app.route("/api/timeline/check", methods=["POST"])
def api_timeline_check():
    data    = request.json or {}
    guessed = data.get("order", [])   # lista de textos en el orden del usuario
    correct = data.get("correct", []) # lista de textos en orden correcto
    hits = sum(1 for a, b in zip(guessed, correct) if a == b)
    mult = {"facil":1,"medio":1.5,"dificil":2,"experto":3}.get(data.get("diff","medio"), 1.5)
    pts  = int((hits * 20 + (50 if hits == len(correct) else 0)) * mult)
    return jsonify({"hits": hits, "total": len(correct), "pts": pts})

# ══════════════════════════════════════════════════════════════════════════
#  PILOTO MISTERIOSO
# ══════════════════════════════════════════════════════════════════════════
PISTAS = [
    ("Nacionalidad",      lambda n,d: d[1].title(),                                  500),
    ("Debut en F1",       lambda n,d: str(d[5]),                                     400),
    ("Año de nacimiento", lambda n,d: str(d[7]),                                     350),
    ("Temporadas en F1",  lambda n,d: f"{d[8]} temporadas",                          300),
    ("Victorias",         lambda n,d: f"{d[2]} victorias",                           200),
    ("Podios",            lambda n,d: f"{d[3]} podios",                              100),
    ("¿Fue campeón?",     lambda n,d: "Sí, fue campeón" if d[4] else "No fue campeón", 50),
]

@app.route("/misterioso")
def misterioso():
    return render_template("games/misterioso.html", all_drivers=ALL_F1_NAMES)

@app.route("/api/misterioso/new")
def api_misterioso_new():
    daily = request.args.get("daily") == "1"
    pool  = [(n, d) for n, d in RAW_F1.items() if d[2] > 0 or d[3] > 0 or d[4]]
    if daily:
        rng = random.Random(daily_seed())
        name, data = rng.choice(sorted(pool, key=lambda x: x[0]))
    else:
        name, data = random.choice(pool)
    pistas = [{"label": p[0], "val": p[1](name, data), "pts": p[2]} for p in PISTAS]
    session["my_name"]   = name
    session["my_pistas"] = pistas
    return jsonify({"total_pistas": len(pistas), "first": pistas[0]})

@app.route("/api/misterioso/pista")
def api_misterioso_pista():
    idx    = int(request.args.get("idx", 0))
    pistas = session.get("my_pistas", [])
    if idx >= len(pistas): return jsonify({"error": "no más pistas"}), 400
    return jsonify(pistas[idx])

@app.route("/api/misterioso/check", methods=["POST"])
def api_misterioso_check():
    data  = request.json or {}
    guess = data.get("guess","").strip().lower()
    pista = int(data.get("pista", 0))
    name  = session.get("my_name","")
    correct = guess == name.lower()
    pts   = PISTAS[min(pista, len(PISTAS)-1)][2] if correct else 0
    d     = RAW_F1.get(name, [])
    info  = f"{', '.join(t.title() for t in d[0][:3])} · {'Campeón' if d[4] else 'Sin título'} · {d[2]} victorias" if d else ""
    return jsonify({"correct": correct, "pts": pts,
                    "name": name.title(), "info": info})

# ══════════════════════════════════════════════════════════════════════════
#  CADENA DE PILOTOS
# ══════════════════════════════════════════════════════════════════════════
def _bfs(start, end):
    if start == end: return [start]
    visited = {start}; queue = deque([[start]])
    while queue:
        path = queue.popleft()
        for nb in _CHAIN_GRAPH.get(path[-1], set()):
            if nb not in visited:
                np = path + [nb]
                if nb == end: return np
                visited.add(nb); queue.append(np)
    return None

def _shared_teams(a, b):
    return set(RAW_F1.get(a,([],))[0]) & set(RAW_F1.get(b,([],))[0])

@app.route("/cadena")
def cadena():
    return render_template("games/cadena.html")

@app.route("/api/cadena/new")
def api_cadena_new():
    pool = sorted(_CHAIN_GRAPH.keys())
    for _ in range(100):
        start, end = random.sample(pool, 2)
        path = _bfs(start, end)
        if path and 2 <= len(path)-1 <= 6:
            session["ch_start"] = start
            session["ch_end"]   = end
            neighbors = sorted(_CHAIN_GRAPH.get(start, set()))
            return jsonify({"start": start.title(), "end": end.title(),
                            "optimal": len(path)-1,
                            "neighbors": [n.title() for n in neighbors]})
    start, end = random.sample(pool, 2)
    session["ch_start"] = start; session["ch_end"] = end
    return jsonify({"start": start.title(), "end": end.title(), "optimal": 3,
                    "neighbors": [n.title() for n in sorted(_CHAIN_GRAPH.get(start, set()))]})

@app.route("/api/cadena/step", methods=["POST"])
def api_cadena_step():
    data   = request.json or {}
    prev   = data.get("prev","").lower()
    chosen = data.get("chosen","").lower()
    chain  = [c.lower() for c in data.get("chain", [])]
    end    = session.get("ch_end","").lower()

    if chosen in chain:
        return jsonify({"error": f"{chosen.title()} ya está en la cadena"})
    shared = _shared_teams(prev, chosen)
    if not shared:
        return jsonify({"error": f"{prev.title()} y {chosen.title()} nunca fueron compañeros"})

    chain.append(chosen)
    won = chosen == end
    neighbors = sorted(_CHAIN_GRAPH.get(chosen, set()) - set(chain))
    optimal_path = _bfs(session.get("ch_start",""), session.get("ch_end",""))
    return jsonify({
        "ok": True, "won": won,
        "neighbors": [n.title() for n in neighbors],
        "optimal_path": [p.title() for p in (optimal_path or [])] if won else []
    })

# ══════════════════════════════════════════════════════════════════════════
#  STATS EXTREMAS (Verdadero/Falso)
# ══════════════════════════════════════════════════════════════════════════
STATEMENTS = [
    ("Michael Schumacher ganó 7 Campeonatos del Mundo de F1.", True, "Schumacher: 1994, 1995 y 2000-2004."),
    ("Lewis Hamilton tiene más victorias que Schumacher.", True, "Hamilton 105 victorias, Schumacher 91."),
    ("Senna nunca ganó el Campeonato del Mundo.", False, "Senna ganó en 1988, 1990 y 1991."),
    ("El GP de Mónaco es el más lento del calendario.", True, "Velocidad promedio ~161 km/h."),
    ("Verstappen ganó 4 títulos consecutivos (2021-2024).", True, "2021, 2022, 2023 y 2024 con Red Bull."),
    ("Ferrari tiene más títulos de constructores que Mercedes.", True, "Ferrari 16, Mercedes 8."),
    ("Monza es conocido como el Templo de la Velocidad.", True, "Por su alta velocidad promedio."),
    ("Alonso ganó sus dos títulos con McLaren.", False, "Los ganó con Renault en 2005 y 2006."),
    ("El DRS se introdujo en F1 en 2011.", True, "Sistema de reducción de resistencia aerodinámica."),
    ("Vettel ganó 4 títulos consecutivos con Red Bull.", True, "2010, 2011, 2012 y 2013."),
    ("El Halo fue introducido en 2018.", True, "Dispositivo de protección de la cabeza."),
    ("Ferrari ha participado en todas las temporadas de F1.", True, "Desde la primera temporada en 1950."),
    ("El GP de Singapur fue el primer GP nocturno.", True, "2008, bajo iluminación artificial."),
    ("Alain Prost ganó 4 Campeonatos del Mundo.", True, "1985, 1986, 1989 y 1993."),
    ("Los motores actuales de F1 son V6 turbo.", True, "Desde 2014, V6 turbo híbridos de 1.6L."),
    ("Damon Hill es hijo de otro campeón de F1.", True, "Graham Hill fue campeón en 1962 y 1968."),
    ("Nico Rosberg se retiró 5 días después de ganar el título.", True, "Anunció su retiro el 2 de diciembre de 2016."),
    ("Lewis Hamilton ganó su primer título con McLaren.", True, "2008 con McLaren. Los otros 6 con Mercedes."),
    ("Brawn GP existió solo una temporada.", True, "Ganó el campeonato 2009 y fue vendido a Mercedes."),
    ("Verstappen tiene el récord de victorias en una temporada.", True, "19 victorias en 2023, récord absoluto."),
    ("Mick Schumacher, hijo de Michael, corrió en F1.", True, "Con Haas en 2021 y 2022."),
    ("Oscar Piastri debutó en F1 con McLaren.", True, "Debutó con McLaren en 2023."),
    ("Senna y Prost fueron compañeros en McLaren.", True, "En 1988 y 1989, rivalidad histórica."),
    ("Carlos Sainz ganó su primera carrera en Gran Bretaña 2022.", True, "Primera victoria con Ferrari en Silverstone."),
    ("Lando Norris ganó su primera carrera en Miami 2024.", True, "Primera victoria tras años de carreras cercanas."),
    ("El motor de F1 puede girar a más de 15.000 RPM.", True, "Límite de 15.000 RPM en los motores actuales."),
    ("Kimi Räikkönen ganó el título 2007 con Ferrari.", True, "Con 1 punto de ventaja en la última carrera."),
    ("George Russell ganó su primera carrera en Brasil 2022.", True, "Con Mercedes en el GP de Brasil."),
    ("Sergio Pérez ganó su primera victoria con Racing Point.", True, "GP de Sakhir 2020."),
    ("Jenson Button ganó el título 2009 con Brawn GP.", True, "El revolucionario BGP 001 con doble difusor."),
]

@app.route("/stats")
def stats():
    return render_template("games/stats.html")

@app.route("/api/stats/next")
def api_stats_next():
    daily = request.args.get("daily") == "1"
    idx   = int(request.args.get("idx", 0))
    used  = session.get("stats_used", [])
    pool  = [i for i in range(len(STATEMENTS)) if i not in used]
    if not pool:
        used = []; pool = list(range(len(STATEMENTS)))
        session["stats_used"] = []
    if daily:
        i = (daily_seed() + idx) % len(pool)
    else:
        i = random.randrange(len(pool))
    chosen = pool[i]
    used.append(chosen)
    session["stats_used"] = used
    session["stats_current"] = chosen
    stmt, _, _ = STATEMENTS[chosen]
    return jsonify({"statement": stmt, "idx": chosen})

@app.route("/api/stats/check", methods=["POST"])
def api_stats_check():
    data   = request.json or {}
    answer = data.get("answer")
    idx    = session.get("stats_current", 0)
    stmt, correct, explanation = STATEMENTS[idx]
    hit = answer == correct
    return jsonify({"correct": hit, "explanation": explanation, "was": correct})

# ══════════════════════════════════════════════════════════════════════════
#  ADIVINA LA VUELTA
# ══════════════════════════════════════════════════════════════════════════
QUALY_DATA = [
    ("Michael Schumacher","Spa-Francorchamps",2004,"1:55.515","Récord de la era V10 en Spa"),
    ("Ayrton Senna","Mónaco",1990,"1:21.314","Senna dominó Mónaco en qualy"),
    ("Ayrton Senna","Mónaco",1988,"1:23.998","1.4 segundos por delante del segundo"),
    ("Lewis Hamilton","Silverstone",2020,"1:24.303","Récord histórico de Silverstone"),
    ("Lewis Hamilton","Spa-Francorchamps",2020,"1:41.252","Hamilton dominó Spa en 2020"),
    ("Max Verstappen","Silverstone",2021,"1:26.134","Pole en Silverstone el año del título"),
    ("Max Verstappen","Abu Dhabi",2021,"1:22.109","Pole en la carrera que le dio el primer título"),
    ("Lewis Hamilton","Hungría",2020,"1:13.447","Récord del Hungaroring con Hamilton"),
    ("Charles Leclerc","Mónaco",2022,"1:11.376","Leclerc lideró toda la qualy en casa"),
    ("Nico Rosberg","Mónaco",2016,"1:13.622","Último año de Rosberg en F1"),
    ("Lewis Hamilton","Italia",2019,"1:19.307","Récord de Monza con el W10"),
    ("Max Verstappen","Países Bajos",2021,"1:08.885","Zandvoort de regreso al calendario"),
    ("Sebastian Vettel","Italia",2008,"1:37.555","Primera pole de Vettel en F1"),
    ("Lewis Hamilton","Mónaco",2019,"1:10.166","Pole record en Mónaco"),
    ("Max Verstappen","Bahréin",2023,"1:29.708","Pole inaugural de su temporada récord"),
    ("Charles Leclerc","Bahréin",2022,"1:29.402","Leclerc inició 2022 dominando con el F1-75"),
    ("Lando Norris","Miami",2024,"1:27.241","Primera pole de Norris en F1"),
    ("Carlos Sainz","Singapur",2023,"1:30.984","Primera pole de Sainz, ganó la carrera"),
    ("Fernando Alonso","Hungría",2006,"1:19.599","Alonso en su mejor forma con Renault"),
    ("Max Verstappen","Japón",2022,"1:29.304","Pole en Suzuka en el año del dominio total"),
]

def _parse_time(t):
    mins, rest = t.split(":")
    secs, ms   = rest.split(".")
    return int(mins)*60000 + int(secs)*1000 + int(ms)

def _calc_pts(diff):
    if diff <=   50: return 500
    if diff <=  200: return 400
    if diff <=  500: return 300
    if diff <= 1000: return 200
    if diff <= 2000: return 100
    return 0

@app.route("/vuelta")
def vuelta():
    return render_template("games/vuelta.html")

@app.route("/api/vuelta/next")
def api_vuelta_next():
    daily = request.args.get("daily") == "1"
    idx   = int(request.args.get("idx", 0))
    used  = session.get("vu_used", [])
    pool  = [i for i in range(len(QUALY_DATA)) if i not in used]
    if not pool:
        used = []; pool = list(range(len(QUALY_DATA)))
        session["vu_used"] = []
    i     = (daily_seed() + idx) % len(pool) if daily else random.randrange(len(pool))
    chosen = pool[i]
    used.append(chosen); session["vu_used"] = used
    session["vu_current"] = chosen
    p, c, yr, t, info = QUALY_DATA[chosen]
    return jsonify({"pilot": p, "circuit": c, "year": yr, "info_hint": "Pole position"})

@app.route("/api/vuelta/check", methods=["POST"])
def api_vuelta_check():
    data   = request.json or {}
    m, s, ms = int(data.get("min",0)), int(data.get("sec",0)), int(data.get("ms",0))
    guess_ms = m*60000 + s*1000 + ms
    idx    = session.get("vu_current", 0)
    _, _, _, correct_t, info = QUALY_DATA[idx]
    correct_ms = _parse_time(correct_t)
    diff   = abs(guess_ms - correct_ms)
    pts    = _calc_pts(diff)
    return jsonify({"pts": pts, "diff_ms": diff,
                    "correct": correct_t, "info": info})

# ══════════════════════════════════════════════════════════════════════════
#  F1 WORDLE
# ══════════════════════════════════════════════════════════════════════════
WORD_LIST = sorted(set(
    name.strip().split()[-1].upper()
    for name in RAW_F1
    if 4 <= len(name.strip().split()[-1]) <= 8
    and name.strip().split()[-1].isalpha()
))

def _check_wordle(guess, answer):
    result = ["gray"] * len(guess)
    ans_chars = list(answer)
    for i, (g, a) in enumerate(zip(guess, answer)):
        if g == a: result[i] = "green"; ans_chars[i] = None
    for i, g in enumerate(guess):
        if result[i] == "green": continue
        if g in ans_chars: result[i] = "yellow"; ans_chars[ans_chars.index(g)] = None
    return result

@app.route("/wordle")
def wordle():
    return render_template("games/wordle.html")

@app.route("/api/wordle/answer")
def api_wordle_answer():
    daily = request.args.get("daily") == "1"
    if daily:
        rng    = random.Random(daily_seed())
        answer = rng.choice(WORD_LIST)
    else:
        answer = random.choice(WORD_LIST)
    session["wordle_answer"] = answer
    return jsonify({"length": len(answer)})

@app.route("/api/wordle/guess", methods=["POST"])
def api_wordle_guess():
    data   = request.json or {}
    guess  = data.get("guess","").upper()
    answer = session.get("wordle_answer","")
    if len(guess) != len(answer):
        return jsonify({"error": f"La palabra debe tener {len(answer)} letras"}), 400
    result = _check_wordle(guess, answer)
    won    = all(r == "green" for r in result)
    return jsonify({"result": result, "won": won,
                    "answer": answer if won or data.get("last") else None})

# ══════════════════════════════════════════════════════════════════════════
#  ¿CUÁNTOS PUNTOS?
# ══════════════════════════════════════════════════════════════════════════
POINTS_DATA = [
    ("Michael Schumacher",2004,148,"Su mejor temporada: 13 victorias de 18 carreras."),
    ("Michael Schumacher",2002,144,"11 victorias, 5 segundos."),
    ("Michael Schumacher",2001,123,"9 victorias con Ferrari."),
    ("Ayrton Senna",1988,90,"15 de 16 carreras ganadas con McLaren-Honda."),
    ("Ayrton Senna",1991,96,"7 victorias, último campeonato de Senna."),
    ("Alain Prost",1993,99,"7 victorias con Williams, se retiró campeón."),
    ("Nigel Mansell",1992,108,"9 victorias con el Williams FW14B activo."),
    ("Mika Häkkinen",1998,100,"8 victorias, primer título con McLaren."),
    ("Fernando Alonso",2005,133,"7 victorias, primer campeonato con Renault."),
    ("Fernando Alonso",2006,134,"7 victorias, segundo título con Renault."),
    ("Kimi Räikkönen",2007,110,"Ganó el título en la última carrera."),
    ("Lewis Hamilton",2008,98,"Primer título en la última curva."),
    ("Lewis Hamilton",2014,384,"11 victorias con el Mercedes W05."),
    ("Lewis Hamilton",2018,408,"11 victorias, quinto título récord."),
    ("Lewis Hamilton",2019,413,"11 victorias, sexto título."),
    ("Lewis Hamilton",2020,347,"11 victorias en 17 carreras."),
    ("Jenson Button",2009,95,"6 victorias con el Brawn BGP 001."),
    ("Nico Rosberg",2016,385,"9 victorias, campeón y retirado 5 días después."),
    ("Sebastian Vettel",2011,392,"15 victorias, dominó con el RB7."),
    ("Sebastian Vettel",2013,397,"13 victorias consecutivas al final."),
    ("Max Verstappen",2021,395,"10 victorias, título en la última vuelta."),
    ("Max Verstappen",2022,454,"15 victorias, nuevo récord de puntos."),
    ("Max Verstappen",2023,575,"19 victorias de 22, récord absoluto."),
    ("Max Verstappen",2024,437,"9 victorias, cuarto título consecutivo."),
    ("Charles Leclerc",2022,308,"3 victorias, subcampeón con Ferrari."),
    ("Lando Norris",2024,374,"4 victorias, subcampeón ante Verstappen."),
    ("Sebastian Vettel",2010,256,"5 victorias, campeón en la última carrera."),
    ("Lewis Hamilton",2017,363,"9 victorias, cuarto título ante Vettel."),
    ("Lewis Hamilton",2015,381,"10 victorias, tercer título."),
    ("George Russell",2022,275,"1 victoria en Brasil."),
]
PTS_TABLE = [500, 350, 200, 100, 50]

@app.route("/puntos")
def puntos():
    return render_template("games/puntos.html")

@app.route("/api/puntos/next")
def api_puntos_next():
    daily = request.args.get("daily") == "1"
    idx   = int(request.args.get("idx", 0))
    used  = session.get("pu_used", [])
    pool  = [i for i in range(len(POINTS_DATA)) if i not in used]
    if not pool:
        used = []; pool = list(range(len(POINTS_DATA)))
        session["pu_used"] = []
    i      = (daily_seed() + idx) % len(pool) if daily else random.randrange(len(pool))
    chosen = pool[i]
    used.append(chosen); session["pu_used"] = used
    session["pu_current"] = chosen
    pilot, year, pts, info = POINTS_DATA[chosen]
    session["pu_answer"]  = pts
    return jsonify({"pilot": pilot, "year": year, "initial": max(1, pts//2)})

@app.route("/api/puntos/check", methods=["POST"])
def api_puntos_check():
    data    = request.json or {}
    guess   = int(data.get("guess", 0))
    intento = int(data.get("intento", 0))
    correct = session.get("pu_answer", 0)
    idx     = session.get("pu_current", 0)
    _, _, _, info = POINTS_DATA[idx]
    if guess == correct:
        pts = PTS_TABLE[min(intento, len(PTS_TABLE)-1)]
        return jsonify({"result": "win", "pts": pts, "correct": correct, "info": info})
    elif guess < correct:
        return jsonify({"result": "low", "pts": 0})
    else:
        return jsonify({"result": "high", "pts": 0})

# ══════════════════════════════════════════════════════════════════════════
#  ¿EN QUÉ CIRCUITO?
# ══════════════════════════════════════════════════════════════════════════
FLAG_MAP = {
    "Mónaco":"🇲🇨","Italia":"🇮🇹","Gran Bretaña":"🇬🇧","Bélgica":"🇧🇪",
    "Japón":"🇯🇵","Brasil":"🇧🇷","España":"🇪🇸","Emiratos Árabes":"🇦🇪",
    "Hungría":"🇭🇺","Países Bajos":"🇳🇱","Alemania":"🇩🇪","Arabia Saudí":"🇸🇦",
    "Bahréin":"🇧🇭","Australia":"🇦🇺","China":"🇨🇳","Estados Unidos":"🇺🇸",
    "México":"🇲🇽","Singapur":"🇸🇬","Azerbaiyán":"🇦🇿","Canadá":"🇨🇦",
}

@app.route("/circuito")
def circuito():
    return render_template("games/circuito.html")

@app.route("/api/circuito/next")
def api_circuito_next():
    daily = request.args.get("daily") == "1"
    idx   = int(request.args.get("idx", 0))
    used  = session.get("ci_used", [])
    keys  = list(F1_CIRCUITS.keys())
    pool  = [k for k in keys if k not in used]
    if not pool: used = []; pool = keys[:]
    if daily:
        key = pool[(daily_seed() + idx) % len(pool)]
    else:
        key = random.choice(pool)
    used.append(key); session["ci_used"] = used
    session["ci_key"] = key
    # 4 opciones
    others  = [k for k in keys if k != key]
    wrong   = random.sample(others, min(3, len(others)))
    options = wrong + [key]; random.shuffle(options)
    opts_out = [{"name": k,
                 "flag": FLAG_MAP.get(F1_CIRCUITS[k].get("pais",""),"🏁")}
                for k in options]
    data = F1_CIRCUITS[key]
    return jsonify({
        "options": opts_out,
        "first_pista": data.get("caracteristicas",[""])[0],
        "total_pistas": len(data.get("caracteristicas",[])),
    })

@app.route("/api/circuito/pista")
def api_circuito_pista():
    idx = int(request.args.get("idx", 0))
    key = session.get("ci_key","")
    data = F1_CIRCUITS.get(key, {})
    caract = data.get("caracteristicas",[])
    if idx >= len(caract): return jsonify({"error": "no más pistas"}), 400
    PTS = [600,450,300,200,100,50]
    return jsonify({"pista": caract[idx], "pts": PTS[min(idx, len(PTS)-1)]})

@app.route("/api/circuito/check", methods=["POST"])
def api_circuito_check():
    data  = request.json or {}
    guess = data.get("guess","")
    pista_idx = int(data.get("pista_idx", 0))
    key   = session.get("ci_key","")
    correct = guess == key
    PTS   = [600,450,300,200,100,50]
    pts   = PTS[min(pista_idx, len(PTS)-1)] if correct else 0
    circ_data = F1_CIRCUITS.get(key, {})
    info  = f"{circ_data.get('ciudad','')} · {circ_data.get('pais','')}"
    return jsonify({"correct": correct, "pts": pts,
                    "correct_key": key, "info": info})

# ══════════════════════════════════════════════════════════════════════════
#  AUTOCOMPLETE API
# ══════════════════════════════════════════════════════════════════════════
@app.route("/api/drivers")
def api_drivers():
    series = request.args.get("series","f1")
    if series == "f2": return jsonify(ALL_F2_NAMES)
    if series == "f3": return jsonify(ALL_F3_NAMES)
    if series == "mixed": return jsonify(ALL_MIXED)
    if series == "gp": return jsonify(ALL_GP_DRIVERS)
    return jsonify(ALL_F1_NAMES)

@app.route("/api/constructors")
def api_constructors():
    return jsonify([t.title() for t in ALL_CONSTRUCTORS])

# ══════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    app.run(debug=True)
