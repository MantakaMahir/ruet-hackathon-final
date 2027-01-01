// Live pages: load the same page again every 4 seconds and show it if something changed.
const live = document.querySelector("main[data-live]");
let last = live?.innerHTML;

async function refresh() {
  if (document.hidden || live.querySelector("button:focus")) return;
  const answer = await fetch(location.href);
  if (answer.redirected) return location.reload(); // signed out
  if (!answer.ok && answer.status !== 403) return; // keep the last good page during a short failure
  const page = new DOMParser().parseFromString(await answer.text(), "text/html");
  if (page.title !== document.title) return location.reload(); // approved or suspended meanwhile
  const fresh = page.querySelector("main").innerHTML;
  if (fresh === last) return;
  last = fresh;
  const openParts = [...live.querySelectorAll("details[open]")].map((part) => part.id);
  live.innerHTML = fresh;
  openParts.forEach((id) => document.getElementById(id)?.setAttribute("open", ""));
}

if (live) setInterval(() => refresh().catch(() => {}), 4000);
