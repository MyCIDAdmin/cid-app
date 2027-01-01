/**
 * Notfallkopie : eine einzelne HTML-Datei, die sich ohne MyCID und ohne Internet öffnen lässt.
 * Sie enthält nur Chiffrat ; gelesen wird sie mit dem Wiederherstellungscode. Das Skript muss zu
 * `mitCodeOeffnen` und `eintragEntschluesseln` in tresorKrypto passen (siehe Test).
 */
import type { Alles } from "../api/tresor";

const SKRIPT = `
const D=JSON.parse(document.getElementById("daten").textContent),$=i=>document.getElementById(i);
const te=new TextEncoder(),un=t=>Uint8Array.from(atob(t.replace(/-/g,"+").replace(/_/g,"/")),c=>c.charCodeAt(0));
async function oeffne(code){
  const b=await crypto.subtle.importKey("raw",te.encode(code),"HKDF",false,["deriveBits"]);
  const r=await crypto.subtle.deriveBits({name:"HKDF",hash:"SHA-256",salt:te.encode("cid-tresor"),info:te.encode("schluessel")},b,256);
  const auf=async(k,t,z)=>{const p=t.split(".");return crypto.subtle.decrypt({name:"AES-GCM",iv:un(p[1]),additionalData:te.encode(z)},k,un(p[2]))};
  const imp=x=>crypto.subtle.importKey("raw",x,"AES-GCM",false,["decrypt"]);
  const k=await imp(await auf(await imp(r),D.schluessel,"cid-tresor-code"));
  const aus=[];
  for(const e of D.eintraege)aus.push({titel:e.titel,verantwortlich:e.verantwortlich,inhalt:JSON.parse(new TextDecoder().decode(await auf(k,e.inhalt,"cid-tresor:"+e.id)))});
  return aus;
}
function zeile(dl,name,wert,geheim){
  if(!wert)return;const dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=name;
  if(geheim){const b=document.createElement("button");b.type="button";b.textContent="Anzeigen / Afficher";b.onclick=()=>{dd.textContent=wert};dd.append(b)}
  else dd.textContent=wert;dl.append(dt,dd);
}
$("f").onsubmit=async ev=>{
  ev.preventDefault();$("m").textContent="";
  if(!globalThis.crypto||!crypto.subtle){$("m").textContent="Bitte in Chrome, Edge oder Firefox öffnen. / Ouvrez ce fichier dans Chrome, Edge ou Firefox.";return}
  try{
    const l=await oeffne($("c").value.toUpperCase().replace(/[^A-Z0-9]/g,""));
    $("c").value="";$("f").hidden=true;
    for(const e of l){const s=document.createElement("section"),h=document.createElement("h2"),dl=document.createElement("dl"),i=e.inhalt;
      h.textContent=e.titel;zeile(dl,"Benutzername / Identifiant",i.benutzername);zeile(dl,"Passwort / Mot de passe",i.passwort,1);
      zeile(dl,"Adresse",i.adresse);zeile(dl,"Codes",i.codes,1);zeile(dl,"Notizen / Notes",i.notizen);
      zeile(dl,"Verantwortlich / Responsable",e.verantwortlich);s.append(h,dl);$("l").append(s)}
  }catch(x){$("m").textContent="Der Code passt nicht zu dieser Datei. / Le code ne correspond pas à ce fichier."}
};`;

const STIL = `body{font:16px/1.5 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#222;background:#fff}
h1{color:#b00020;font-size:1.5rem}section{border:1px solid #ccc;border-radius:10px;padding:.5rem 1rem;margin:1rem 0}h2{font-size:1.05rem;margin:.3rem 0}
dl{display:grid;grid-template-columns:minmax(8rem,13rem) 1fr;gap:.3rem 1rem;margin:.5rem 0}dt{color:#666}dd{margin:0;overflow-wrap:anywhere;white-space:pre-wrap}
input{font:16px monospace;width:100%;box-sizing:border-box;padding:.6rem;border:1px solid #888;border-radius:8px}button{font:inherit;padding:.4rem .9rem;border-radius:8px;border:1px solid #b00020;color:#b00020;background:#fff;margin-top:.5rem}dd button{margin:0;padding:.1rem .6rem}
@media(max-width:30rem){dl{grid-template-columns:1fr;gap:0}dd{margin-bottom:.5rem}}[hidden]{display:none}`;

export function notfallkopie(alles: Alles): string {
  const daten = {
    schluessel: alles.notfall_schluessel,
    eintraege: alles.eintraege.map(({ id, titel, verantwortlich, inhalt }) => ({
      id,
      titel,
      verantwortlich,
      inhalt,
    })),
  };
  // „<“ maskiert, damit kein Titel das Skript-Element beenden kann.
  const json = JSON.stringify(daten).replace(/</g, "\\u003c");
  const stand = new Date(alles.stand).toLocaleDateString("de-DE");
  return `<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src 'none';script-src 'unsafe-inline';style-src 'unsafe-inline'"><title>MyCID Notfallkopie ${stand}</title><style>${STIL}</style>
<h1>MyCID: Notfallkopie des Tresors</h1><p>Stand / État : ${stand} · ${alles.eintraege.length} Einträge / éléments</p>
<form id="f"><label>Wiederherstellungscode / Code de récupération<input id="c" autocomplete="off" spellcheck="false" required></label><button>Öffnen / Ouvrir</button></form>
<p id="m" role="alert"></p><div id="l"></div>
<script type="application/json" id="daten">${json}</script><script>${SKRIPT}</script></html>`;
}
