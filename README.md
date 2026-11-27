# Rafaelango en Juárez

Juego 3D de vaqueros en las calles reales de Juárez, Chiapas, con multijugador por códigos de sala.

- `public/` — el juego (HTML + datos del mapa).
- `src/index.js` — servidor multijugador (Cloudflare Worker + Durable Object por sala).
- `wrangler.jsonc` — configuración de Cloudflare.

## Publicar
Cloudflare → Workers & Pages → Crear → Importar un repositorio → elegir este repositorio → Desplegar.
Cada vez que se sube un cambio a GitHub, Cloudflare publica la nueva versión sola.

## Probar en la computadora
```
npm install
npx wrangler dev
```

Calles y vías: © colaboradores de OpenStreetMap (ODbL).
