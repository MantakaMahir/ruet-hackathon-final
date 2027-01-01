// Puts the build where FastAPI serves it: app/web/site/.
import { cpSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";

const built = fileURLToPath(new URL("../out/", import.meta.url));
const site = process.env.SITE_FOLDER ?? fileURLToPath(new URL("../../app/web/site/", import.meta.url));
rmSync(site, { recursive: true, force: true });
cpSync(built, site, { recursive: true });
console.log(`Copied the build to ${site}`);
