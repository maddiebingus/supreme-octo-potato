const canvas = document.getElementById("game");
canvas.width = window.innerWidth;
canvas.height = window.innerHeight;
const ctx = canvas.getContext("2d");

const BASE_W = 800;
const BASE_H = 600;
const PLAYER_SIZE = 50;

let socket = io();
let players = {};
let keys = { w: false, a: false, s: false, d: false, attack:false };
let hoverReady = false;
let readyButton = null;
let gameStarted = false;
let readySent = false;
let attackCd = 0;
let playerName = null;
let playerRegistered = false;

const nameInput = document.getElementById("playerName");

// ---- Input ----
nameInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
        const name = nameInput.value.trim();
        if(!name) return;

        playerName = name;
        localStorage.setItem("playerName", name)
        socket.emit("set_name", { name });
        playerRegistered = true;
        nameInput.style.display = "none";
    }
});

window.addEventListener("load", () => {
    const savedName = localStorage.getItem("playerName");
    if (savedName) {
        playerName = savedName;
        nameInput.value = savedName;
        nameInput.style.display = "none";

        // Warte, bis Socket verbunden ist, bevor Name gesendet wird
        if (socket.connected) {
            socket.emit("set_name", { name: savedName });
            playerRegistered = true;
        } else {
            socket.once("connect", () => {
                socket.emit("set_name", { name: savedName });
                playerRegistered = true;
            });
        }
    }
    else {
        nameInput.style.display = "block";
        playerRegistered = false;
    }
});

document.addEventListener("keydown", (e) => {
    if (["w","a","s","d"].includes(e.key)) keys[e.key] = true;
    if (e.key === " ") keys.attack = true;
});

document.addEventListener("keyup", (e) => {
    if (["w","a","s","d"].includes(e.key)) keys[e.key] = false;
    if (e.key === " ") {
        keys.attack = false;
        socket.emit("attack");
    }
});

// ---- Mouse Ready Button ----
canvas.addEventListener("click", (e) => {
    if (!readyButton || readySent || gameStarted) return;
    const rect = canvas.getBoundingClientRect();
    const mx = (e.clientX - rect.left) * (canvas.width / rect.width);
    const my = (e.clientY - rect.top) * (canvas.height / rect.height);
    if (mx >= readyButton.x && mx <= readyButton.x + readyButton.w &&
        my >= readyButton.y && my <= readyButton.y + readyButton.h) {
        socket.emit("player_ready");
        readySent = true;
    }
});

canvas.addEventListener("mousemove", (e) => {
    if (!readyButton || readySent || gameStarted) {
        hoverReady = false;
        return;
    }
    const rect = canvas.getBoundingClientRect();
    const mx = (e.clientX - rect.left) * (canvas.width / rect.width);
    const my = (e.clientY - rect.top) * (canvas.height / rect.height);
    hoverReady = mx >= readyButton.x && mx <= readyButton.x + readyButton.w &&
                 my >= readyButton.y && my <= readyButton.y + readyButton.h;
});

// ---- Socket Events ----
socket.on("connect", () => {
    socket.emit("set_canvas_size", { width: canvas.width, height: canvas.height });
});

socket.on("game_state", (data) => players = data);
socket.on("game_start", () => { gameStarted = true; readyButton = null; });
socket.on("game_over", (data) => { alert("Sieger: " + data.winner);
    setTimeout(() => {
        location.reload();
    }, 1000)
});

// ---- Resize ----
window.addEventListener("resize", () => {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
});

let lastDx = 0, lastDy = 0;

// ---- Game Loop ----
function gameLoop() {

    if (!playerName || !playerRegistered || !gameStarted || !players[socket.id]?.in_game) {
    draw();
    requestAnimationFrame(gameLoop);
    return;
}
    // Skalierung
    const scaleX = canvas.width / BASE_W;
    const scaleY = canvas.height / BASE_H;

    // ---- Bewegung ----
    let dx = 0, dy = 0;
    if (keys.w) dy -= 1.5;
    if (keys.s) dy += 1.5;
    if (keys.a) dx -= 1.5;
    if (keys.d) dx += 1.5;
    
    // ---- Server Update senden ----
    if (gameStarted) {
        socket.emit("move", { dx, dy });
    }

    draw(); // immer zeichnen
    requestAnimationFrame(gameLoop);
}

requestAnimationFrame(gameLoop);



// ---- Draw Funktionen ----
function draw() {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    const scaleX = canvas.width / BASE_W;
    const scaleY = canvas.height / BASE_H;

    drawPlatform(scaleX, scaleY);

    for (let id in players) {
        const p = players[id];
        let alpha = 1;
        if (!p.alive) alpha = 0.4;
        if (p.falling) alpha = 0.5;

        ctx.globalAlpha = alpha;
        ctx.fillStyle = p.color;
        ctx.fillRect(
            p.x * scaleX,
            p.y * scaleY,
            PLAYER_SIZE * scaleX,
            PLAYER_SIZE * scaleY
        );
        ctx.globalAlpha = 1;

        // Name
        ctx.fillStyle = "white";
        ctx.font = `${16 * scaleY}px Arial`;
        ctx.textAlign = "center";
        ctx.fillText(p.name, p.x*scaleX + (PLAYER_SIZE*scaleX)/2, p.y*scaleY - 10*scaleY);

        // Hitradius
        if (id === socket.id && keys.attack) {
            ctx.fillStyle = "rgba(76, 72, 72, 0.52)";
            const hitSize = 50;
            let hitX = p.x*scaleX + PLAYER_SIZE/2 - hitSize/2;
            let hitY = p.y*scaleY + PLAYER_SIZE/2 - hitSize/2;
            const offset = PLAYER_SIZE;
            if (keys.w) hitY -= offset;
            else if (keys.s) hitY += offset;
            else if (keys.a) hitX -= offset;
            else if (keys.d) hitX += offset;
            else hitY -= offset;
            ctx.fillRect(hitX, hitY, hitSize, hitSize);
        }

        // Ready Anzeige
        if (p.ready && !gameStarted) {
            const readyOffsetY = PLAYER_SIZE * scaleY + 25;
            ctx.strokeStyle = "black";
            ctx.lineWidth = 2;
            ctx.strokeRect(p.x*scaleX-5, p.y*scaleY+readyOffsetY - 10, 
                           60*scaleX, 20*scaleY);
            ctx.fillStyle = "lime";
            ctx.font = `${14*scaleY}px Arial`;
            ctx.fillText("Ready", p.x*scaleX + 25 * scaleX,
                                  p.y*scaleY + readyOffsetY + 15);
        }
    }

    drawReadyButton();
}

function drawReadyButton() {
    if (gameStarted || readySent || !players[socket.id] || players[socket.id].in_game) return;
    readyButton = { x: canvas.width/2-100, y: canvas.height/2-30, w:200, h:60 };
    ctx.fillStyle = hoverReady ? "#1bb74fff" : "#333";
    ctx.fillRect(readyButton.x, readyButton.y, readyButton.w, readyButton.h);
    ctx.fillStyle = "white";
    ctx.font = "24px Arial";
    ctx.textAlign = "center";
    ctx.fillText("Ready", canvas.width/2, readyButton.y + 38);
}

function drawPlatform(scaleX=1, scaleY=1) {
    const margin = 50;
    ctx.fillStyle = "#999";
    ctx.fillRect(margin*scaleX, margin*scaleY, (BASE_W-2*margin)*scaleX, (BASE_H-2*margin)*scaleY);
    const holeX = margin + (BASE_W-2*margin-150)/2;
    const holeY = margin + (BASE_H-2*margin-150)/2;
    ctx.clearRect(holeX*scaleX, holeY*scaleY, 150*scaleX, 150*scaleY);
    ctx.strokeStyle = "black";
    ctx.lineWidth = 2;
    ctx.strokeRect(margin*scaleX, margin*scaleY, (BASE_W-2*margin)*scaleX, (BASE_H-2*margin)*scaleY);
    ctx.lineWidth = 3;
    ctx.strokeRect(holeX*scaleX, holeY*scaleY, 150*scaleX, 150*scaleY);
}
