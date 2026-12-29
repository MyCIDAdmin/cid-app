/**
 * Unsichtbare Mensch-Prüfung bei der Registrierung (Gegenstück zu apps/accounts/mensch.py) :
 * sucht n, sodass SHA-256("<aufgabe>:<n>") mit `bits` Nullbits beginnt. Eigenes SHA-256, weil
 * crypto.subtle nur asynchron arbeitet und für viele kleine Hashes deutlich langsamer ist.
 */
const PRIM: number[] = [];
for (let n = 2; PRIM.length < 64; n++) if (PRIM.every((p) => n % p)) PRIM.push(n);
const bruch = (x: number) => ((x - Math.floor(x)) * 2 ** 32) | 0;
const H0 = PRIM.slice(0, 8).map((p) => bruch(Math.sqrt(p)));
const K = PRIM.map((p) => bruch(Math.cbrt(p)));

/** SHA-256 eines ASCII-Texts als acht 32-Bit-Wörter. */
export function sha256(text: string): Int32Array {
  const laenge = text.length;
  const worte = new Int32Array((((laenge + 8) >> 6) + 1) * 16);
  for (let i = 0; i < laenge; i++) worte[i >> 2] |= text.charCodeAt(i) << (24 - (i % 4) * 8);
  worte[laenge >> 2] |= 0x80 << (24 - (laenge % 4) * 8);
  worte[worte.length - 1] = laenge * 8;

  const h = Int32Array.from(H0);
  const w = new Int32Array(64);
  const rot = (x: number, n: number) => (x >>> n) | (x << (32 - n));
  for (let block = 0; block < worte.length; block += 16) {
    for (let i = 0; i < 64; i++) {
      if (i < 16) w[i] = worte[block + i];
      else {
        const a = w[i - 15];
        const b = w[i - 2];
        w[i] =
          (rot(b, 17) ^ rot(b, 19) ^ (b >>> 10)) +
          w[i - 7] +
          (rot(a, 7) ^ rot(a, 18) ^ (a >>> 3)) +
          w[i - 16];
      }
    }
    let [a, b, c, d, e, f, g, j] = h;
    for (let i = 0; i < 64; i++) {
      const t1 =
        (j + (rot(e, 6) ^ rot(e, 11) ^ rot(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
      const t2 = ((rot(a, 2) ^ rot(a, 13) ^ rot(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) | 0;
      j = g;
      g = f;
      f = e;
      e = (d + t1) | 0;
      d = c;
      c = b;
      b = a;
      a = (t1 + t2) | 0;
    }
    [a, b, c, d, e, f, g, j].forEach((x, i) => (h[i] += x));
  }
  return h;
}

/** Rechnet in kleinen Portionen, damit die Seite bedienbar bleibt. */
export async function loeseAufgabe(aufgabe: string, bits: number): Promise<string> {
  for (let n = 0; ;) {
    const ende = Date.now() + 25;
    while (Date.now() < ende) {
      for (let i = 0; i < 200; i++, n++) {
        if (sha256(`${aufgabe}:${n}`)[0] >>> (32 - bits) === 0) return String(n);
      }
    }
    await new Promise((weiter) => setTimeout(weiter, 0));
  }
}
