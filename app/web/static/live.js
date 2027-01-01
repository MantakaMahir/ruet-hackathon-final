// Live pages: load the same page again every 4 seconds and show it if something changed.
const live = document.querySelector("main[data-live]");
const offline = document.getElementById("offline");
let last = live?.innerHTML;

async function refresh() {
  if (document.hidden || live.querySelector(":is(button, select, textarea):focus")) return;
  const answer = await fetch(location.href);
  if (answer.redirected) return location.reload(); // signed out
  // Keep the last good page during a failure, and say so.
  if (!answer.ok && answer.status !== 403) throw new Error(answer.status);
  offline.hidden = true;
  const page = new DOMParser().parseFromString(await answer.text(), "text/html");
  if (page.title !== document.title) return location.reload(); // approved or suspended meanwhile
  const fresh = page.querySelector("main").innerHTML;
  if (fresh === last) return;
  last = fresh;
  const openParts = [...live.querySelectorAll("details[open]")].map((part) => part.id);
  const focused = [...live.querySelectorAll("a, summary")].indexOf(document.activeElement);
  live.innerHTML = fresh;
  openParts.forEach((id) => document.getElementById(id)?.setAttribute("open", ""));
  if (focused >= 0) live.querySelectorAll("a, summary")[focused]?.focus({ preventScroll: true });
}

if (live) setInterval(() => refresh().catch(() => { offline.hidden = false; }), 4000);

// Show that a form is being sent, and stop a second click.
addEventListener("submit", (event) => event.submitter?.setAttribute("aria-busy", "true"));
addEventListener("pageshow", () => document.querySelectorAll("[aria-busy]").forEach((button) => button.removeAttribute("aria-busy")));
