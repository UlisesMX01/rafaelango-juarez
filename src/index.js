// Servidor multijugador de "Rafaelango en Juárez".
// Cada sala (código como JUAREZ-4821) es un Durable Object que reparte
// las posiciones de los jugadores cercanos y la hora de salida de la cabalgata.
import { DurableObject } from "cloudflare:workers";

const MAX_JUGADORES = 80;      // por sala
const RADIO_VISTA = 450;       // metros: solo se envían los jugadores cercanos
const MAX_VISIBLES = 40;       // jugadores enviados a cada uno por actualización
const TICK_MS = 120;           // ~8 actualizaciones por segundo

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const m = url.pathname.match(/^\/sala\/([A-Za-z0-9-]{3,32})$/);
    if (m) {
      if (req.headers.get("Upgrade") !== "websocket") {
        return new Response("Esta dirección es para el juego.", { status: 426 });
      }
      const stub = env.SALA.get(env.SALA.idFromName(m[1].toUpperCase()));
      return stub.fetch(req);
    }
    return env.ASSETS.fetch(req);
  },
};

const limpiar = (v) =>
  String(v ?? "")
    .replace(/[\u0000-\u001f\u007f-\u009f­​-‏‪-‮⁠-⁯﻿<>]/g, "")
    .trim()
    .slice(0, 20);
const num = (v, lo, hi) => (typeof v === "number" && Number.isFinite(v) ? Math.max(lo, Math.min(hi, v)) : null);

export class Sala extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.jugadores = new Map();
    this.siguiente = 1;
    this.cab = null;      // hora (ms del servidor) de salida de la cabalgata
    this.cabFin = 0;
    this.raceAt = null;  // hora de salida de la carrera de caballos
    this.timer = null;
  }

  async fetch(req) {
    const pair = new WebSocketPair();
    const [cliente, servidor] = Object.values(pair);
    servidor.accept();
    if (this.jugadores.size >= MAX_JUGADORES) {
      servidor.send(JSON.stringify({ t: "llena" }));
      servidor.close(1013, "Sala llena");
      return new Response(null, { status: 101, webSocket: cliente });
    }
    if (!this.jugadores.size || !this.t0) this.t0 = Date.now(); // el día empieza con el primer jugador
    const id = this.siguiente++;
    const j = { id, ws: servidor, x: 0, z: 0, h: 0, m: 0, n: "Vaquero", o: [0, 1, 1], listo: false, cuenta: 0, ventana: Date.now() };
    this.jugadores.set(id, j);
    servidor.addEventListener("message", (e) => this.mensaje(j, e.data));
    const adios = () => {
      if (this.jugadores.delete(id)) this.todos({ t: "bye", id });
      if (!this.jugadores.size) this.parar();
    };
    servidor.addEventListener("close", adios);
    servidor.addEventListener("error", adios);
    this.enviar(j, {
      t: "hi", id, now: Date.now(), t0: this.t0, cab: this.cabActiva(), race: this.raceAt !== null && Date.now() - this.raceAt < 300000 ? this.raceAt : null,
      names: [...this.jugadores.values()].filter((q) => q !== j).map((q) => [q.id, q.n, q.o]),
    });
    this.arrancar();
    return new Response(null, { status: 101, webSocket: cliente });
  }

  cabActiva() { return this.cab !== null && Date.now() < this.cabFin ? this.cab : null; }

  mensaje(j, data) {
    const ahora = Date.now();
    if (ahora - j.ventana > 1000) { j.ventana = ahora; j.cuenta = 0; }
    if (++j.cuenta > 30 || typeof data !== "string" || data.length > 400) return;
    let d;
    try { d = JSON.parse(data); } catch { return; }
    if (!d || typeof d !== "object") return;
    if (d.t === "p") {
      const x = num(d.x, -4000, 4000), z = num(d.z, -4000, 4000);
      if (x === null || z === null) return;
      j.x = x; j.z = z; j.h = num(d.h, -100, 100) ?? 0; j.m = Number.isInteger(d.m) && d.m >= 0 && d.m <= 6 ? d.m : 0; // 0 a pie, 1 caballo, 2-6 vehículos
      j.listo = true;
    } else if (d.t === "n") {
      j.n = limpiar(d.n) || "Vaquero";
      // ropa: [sombrero, camisa, caballo, personaje (0 vaquero, 1 vaquera), color de camioneta]
      j.o = Array.isArray(d.o) && (d.o.length >= 3 && d.o.length <= 6) && d.o.every((v) => Number.isInteger(v) && v >= 0 && v < 10) ? d.o : [0, 1, 1, 0];
      this.todos({ t: "n", id: j.id, n: j.n, o: j.o }, j);
    } else if (d.t === "cab") {
      if (this.cabActiva() === null) {
        const dur = num(d.dur, 60, 900) ?? 300;
        this.cab = ahora + 8000;
        this.cabFin = this.cab + dur * 1000 + 3000;
        this.todos({ t: "cab", at: this.cab, now: ahora });
      }
    } else if (d.t === "race") {
      if (this.raceAt === null || ahora > this.raceAt + 240000) {
        this.raceAt = ahora + 10000;
        this.todos({ t: "race", at: this.raceAt });
      } else this.enviar(j, { t: "race", at: this.raceAt });
    } else if (d.t === "fin") {
      const ms = num(d.ms, 10000, 1200000);
      if (ms !== null && this.raceAt !== null) this.todos({ t: "fin", id: j.id, n: j.n, ms: Math.round(ms) }, j);
    } else if (d.t === "ping") {
      this.enviar(j, { t: "pong", c: d.c, now: ahora });
    }
  }

  enviar(j, obj) { try { j.ws.send(JSON.stringify(obj)); } catch { /* conexión cerrada */ } }
  todos(obj, excepto) {
    const txt = JSON.stringify(obj);
    for (const j of this.jugadores.values()) if (j !== excepto) { try { j.ws.send(txt); } catch {} }
  }

  arrancar() { if (!this.timer) this.timer = setInterval(() => this.tick(), TICK_MS); }
  parar() { if (this.timer) { clearInterval(this.timer); this.timer = null; } }

  tick() {
    const lista = [...this.jugadores.values()].filter((j) => j.listo);
    const todosVisibles = lista.length <= 25; // en salas chicas todos se ven en el mapa
    for (const j of this.jugadores.values()) {
      const cerca = [];
      for (const q of lista) {
        if (q === j) continue;
        const d = Math.hypot(q.x - j.x, q.z - j.z);
        if (todosVisibles || !j.listo || d < RADIO_VISTA) cerca.push([d, q]);
      }
      cerca.sort((a, b) => a[0] - b[0]);
      const p = cerca.slice(0, MAX_VISIBLES).map(([, q]) => [q.id, Math.round(q.x * 10) / 10, Math.round(q.z * 10) / 10, Math.round(q.h * 100) / 100, q.m]);
      this.enviar(j, { t: "s", p, k: this.jugadores.size - 1 });
    }
  }
}
