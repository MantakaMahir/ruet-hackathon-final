# Golden Hour: design

For bank officers who decide under time pressure. Order of importance on every screen: is money still at risk, how much is saved, what happened, why.

**Structure.** Same pages, order of sections, words and addresses as the Jinja pages in `app/web/templates/`. Only the form gets better.

**Type.** One family, Anek Bangla (variable, self-hosted). Its Bangla and Latin letters are drawn together, so mixed messages look like one text. Page title 28 px / 600, section 20 px / 600, text 17 px / 400, small 15 px. Nothing smaller, except a tag. Numbers in columns use `tabular-nums`. Text of people or the AI goes through `<Said>`: its own direction, language, line breaks, and room for Bangla.

**Colour.** Cool grey page, white surfaces, one deep teal for actions and links. The only other colours say what happened to the money, always next to words:

| Meaning | Token |
| --- | --- |
| Frozen, saved | `frozen`, `frozen-soft` |
| Still at risk, lost, failed, urgent | `risk`, `risk-soft`, `risk-track` |
| Unsure, waiting for a person | `unsure`, `unsure-soft`, `unsure-strong` |
| All good | `good`, `good-soft` |

**Surfaces.** One `<Panel>`: white, 1 px line, 12 px corners, no shadow. Never a panel inside a panel. Inside one, separate with lines or space, or a quiet grey fill. No coloured bar at one side of a box, no gradients, no glass.

**Space.** 4 px grid. Close inside a group, wide between groups: 36 px between sections, 12 px under a section heading, 16 to 20 px inside a panel.

**Controls.** shadcn/ui as in `src/components/ui`. 44 px high, 40 px in a table. One filled button per form, the others outlined. A removing button is outlined in red. Focus is always a 3 px amber outline. Native `<select>` and `<details>`. Icons from lucide, only next to a word.

**Long lists.** `<Pager>`: 10 rows on a page, 6 steps in a case. Filters and search look at all pages. Going back to a list opens the same page.

**Motion.** It shows a change and never makes anyone wait: 150 to 250 ms, ease-out, from something that is already visible. Money draws itself along the path once. A new step opens up and stays tinted for two seconds. A changed result or amount moves to its new value. A page opens with `animate-open`. Nothing moves on a refresh without a change. All of it stops with `prefers-reduced-motion`.

**States.** Loading: grey shapes in the form of the page. Empty: `<Empty>`, says what will appear. No connection: `<Offline>` above the last good data. Error, signed out, no access: `<ProblemPanel>`.

**Widths.** 360, 768 and 1440 px. Under 1024 px two columns become one. Tables scroll inside their panel or become stacked rows. The page itself never scrolls sideways.

**Content Security Policy.** The built page allows no inline style and no outside address. So: no `style="..."` in the built HTML, no `<style>` tags from libraries (no Radix Dialog, Select or ScrollArea, no sonner, no `AnimatePresence mode="popLayout"`). `style={{...}}` on something that is drawn after the data came is fine, because React sets it with script.

Inspired by the Mercury and Wise files of github.com/voltagent/awesome-design-md: Mercury for its pale surfaces with one action colour, Wise for a full set of colours for what happened to money. No brand, name or logo is copied.
