from flask import Flask, render_template
from flask_socketio import SocketIO, emit
from flask import request
import random

app = Flask(__name__)
app.config["SECRET_KEY"] = "secret"
socketio = SocketIO(app, cors_allowed_origins="*")

# ----------------- Spielzustand -----------------
ready_players = set()
players = {}
available_colors = ["red", "blue", "green", "yellow", "purple", "pink", "black"]

BASE_W = 800
BASE_H = 600
PLAYER_SIZE = 30
HITBOX_SIZE = 20
PLATFORM_MARGIN = 50
DEATH_TIME = 30
game_over = False
game_started = False


# Loch
HOLE_W, HOLE_H = 150, 150
HOLE_X = PLATFORM_MARGIN + (BASE_W - 2*PLATFORM_MARGIN - HOLE_W)//2
HOLE_Y = PLATFORM_MARGIN + (BASE_H - 2*PLATFORM_MARGIN - HOLE_H)//2

def is_dead(p):
    hitbox_offset = (PLAYER_SIZE - HITBOX_SIZE) // 2

    hx = p["x"] + hitbox_offset
    hy = p["y"] + hitbox_offset

    LEFT = PLATFORM_MARGIN
    RIGHT = BASE_W - PLATFORM_MARGIN
    TOP = PLATFORM_MARGIN
    BOTTOM = BASE_H - PLATFORM_MARGIN

    if hx + HITBOX_SIZE < LEFT: return True
    if hx > RIGHT: return True
    if hy + HITBOX_SIZE < TOP: return True
    if hy > BOTTOM: return True

    return False
def in_hole(p):
    hitbox_offset = (PLAYER_SIZE - HITBOX_SIZE) // 2

    hx = p["x"] + hitbox_offset
    hy = p["y"] + hitbox_offset

    return (
        hx >= HOLE_X and
        hx + HITBOX_SIZE <= HOLE_X + HOLE_W and
        hy >= HOLE_Y and
        hy + HITBOX_SIZE <= HOLE_Y + HOLE_H
    )

def game_loop():
    while True:
        socketio.emit("game_state",players)
        socketio.sleep(1 / 60)
# Fixe Spawnpunkte innerhalb der Plattform (nur Beispiel-Koordinaten)
SPAWN_POINTS = [
    (PLATFORM_MARGIN + 50, PLATFORM_MARGIN + 50),                    # links oben
    (BASE_W//2 - PLAYER_SIZE//2, PLATFORM_MARGIN + 50),              # mitte oben
    (BASE_W - PLATFORM_MARGIN - 50 - PLAYER_SIZE, PLATFORM_MARGIN + 50), # rechts oben
    (PLATFORM_MARGIN + 50, BASE_H//2 - PLAYER_SIZE//2),              # links mitte
    (BASE_W - PLATFORM_MARGIN - 50 - PLAYER_SIZE, BASE_H//2 - PLAYER_SIZE//2), # rechts mitte
    (PLATFORM_MARGIN + 50, BASE_H - PLATFORM_MARGIN - 50 - PLAYER_SIZE), # links unten
    (BASE_W//2 - PLAYER_SIZE//2, BASE_H - PLATFORM_MARGIN - 50 - PLAYER_SIZE), # mitte unten
    (BASE_W - PLATFORM_MARGIN - 50 - PLAYER_SIZE, BASE_H - PLATFORM_MARGIN - 50 - PLAYER_SIZE) # rechts unten
]


# ----------------- Routes -----------------
@app.route("/")
def index():
    return render_template("index.html")

# ----------------- WebSocket Events -----------------
@socketio.on("connect")
def handle_connect():
    sid = request.sid

    # zufälliger Spawnpunkt
    used_positions = [(p["x"], p["y"]) for p in players.values()]
    free_positions = [sp for sp in SPAWN_POINTS if sp not in used_positions]
    if free_positions:
        x, y = random.choice(free_positions)
    else:
        x, y = SPAWN_POINTS[0]

    # zufällige Farbe
    used_colors = [p["color"] for p in players.values()]
    remaining_colors = [c for c in available_colors if c not in used_colors]
    color = random.choice(remaining_colors) if remaining_colors else random.choice(available_colors)

    players[sid] = {
        "x": x,
        "y": y,
        "vx": 0,
        "vy": 0,
        "color": color,
        "alive": True,
        "ready": False,
        "in_game": False,
        "name": "Spieler",
        "falling": False,
        "death_timer": 0
    }

    emit("game_state", players, broadcast=True)
    print(f"Spieler verbunden: {sid}")

@socketio.on("disconnect")
def handle_disconnect():
    sid = request.sid
    if sid in players:
        del players[sid]
    ready_players.discard(sid)
    emit("game_state", players, broadcast=True)
    print(f"Spieler getrennt: {sid}")

@socketio.on("player_ready")
def handle_player_ready():
    global game_started
    sid = request.sid
    
    if sid not in players:
        return

    players[sid]["ready"] = True
    ready_players.add(sid)

    # Wenn alle Spieler ready sind (mindestens 2 Spieler)
    if len(ready_players) == len(players) and len(players) > 1:
        game_started = True
        for p in players.values():
            p["in_game"] = True
        emit("game_start", broadcast=True)  

@socketio.on("set_name")
def handle_set_name(data):
    sid = request.sid
    if sid not in players:
        return
    name = data.get("name", "Spieler")
    players[sid]["name"] = name
    emit("game_state", players, broadcast=True)


@socketio.on("start_game_for_me")
def handle_start_for_me():
    sid = request.sid
    if sid in players:
        players[sid]["in_game"] = True
        emit("game_state", players, broadcast=True)

@socketio.on("set_canvas_size")
def set_canvas_size(data):
    global canvas_width, canvas_height
    canvas_width = data["width"]
    canvas_height = data["height"]

@socketio.on("move")
def handle_move(data):
    sid = request.sid
    p = players[sid]
    global game_over, game_started

    if not p["in_game"] or not game_started:
        return
    
    if not players[sid]["alive"]:
        return

    # TOD PRÜFEN – komplett außerhalb
    if p["alive"]:
        outside_left   = p["x"] + PLAYER_SIZE < PLATFORM_MARGIN
        outside_right  = p["x"] > BASE_W - PLATFORM_MARGIN
        outside_top    = p["y"] + PLAYER_SIZE < PLATFORM_MARGIN
        outside_bottom = p["y"] > BASE_H - PLATFORM_MARGIN

        if outside_left or outside_right or outside_top or outside_bottom:
            p["alive"] = False
            p["vx"] = 0
            p["vy"] = 0

    if not p["alive"]:
        return

    if sid not in players:
        return

    dx = data.get("dx", 0)
    dy = data.get("dy", 0)
    
    p["vx"] = p.get("vx", 0)
    p["vy"] = p.get("vy", 0)

    # neue Position = alte Position + dx/dy + Knockback
    p["x"] += dx + p["vx"]
    p["y"] += dy + p["vy"]

    p["vx"] *= 0.9
    p["vy"] *= 0.9

    # Death Check
    if not p["falling"] and (is_dead(p) or in_hole(p)):
        p["falling"] = True
        p["death_timer"] = DEATH_TIME

    if p["falling"]:
        p["death_timer"] -= 1
        if p["death_timer"] <= 0:
            p["alive"] = False
            p["falling"] = False
            p["vx"] = 0
            p["vy"] = 0
    
    alive_players = [p for p in players.values() if p["alive"]]

    if len(alive_players) == 1 and game_started and not game_over:
        game_over = True
        game_started = False
        emit("game_over", {
            "winner": alive_players[0]["name"]
        }, broadcast=True)

@socketio.on("attack")
def handle_attack():
    sid = request.sid

    if not players[sid]["alive"]:
        return

    if sid not in players:
        return
    
    attacker = players[sid]
    attack_range = 60
    knockback = 12

    if not game_started or not attacker["in_game"] or not attacker["alive"]:
        return

    for target_id, target in players.items():
        if not target["alive"]:
            continue
        dx = target["x"] - attacker["x"]
        dy = target["y"] - attacker["y"]
        distance = (dx**2 + dy**2)**0.5
        

        if distance < attack_range:
            if distance == 0:
                nx, ny = 0, 0
            else:     
                nx = dx / distance
                ny = dy / distance
                
            target["vx"] += nx * knockback
            target["vy"] += ny * knockback

    emit("game_state", players, broadcast=True)

# ----------------- Server starten -----------------
if __name__ == "__main__":
    print("Server running...")
    socketio.start_background_task(game_loop)
    socketio.run(app, host="0.0.0.0", port=5050, debug=True, allow_unsafe_werkzeug=True)
