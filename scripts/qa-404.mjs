import { chromium } from "playwright";
const b = await chromium.launch({ executablePath: "C:/Program Files/Google/Chrome/Application/chrome.exe" });
const p = await b.newPage();
p.on("response", r => { if (r.status() >= 400) console.log("HTTP", r.status(), r.url()); });
for (const id of ["home","calendar","clubhouse","discovery","my","record","crew-chat","ranking","player-detail","official-clips","verification","onboarding"]) {
  await p.goto(`http://127.0.0.1:8766/?screen=${id}`, { waitUntil: "load" });
  await p.waitForTimeout(100);
}
await b.close();
