"use client";

import { motion, useReducedMotion } from "motion/react";
import { useEffect, useId, useState } from "react";
import { Panel } from "@/components/app/parts";
import { useViewer } from "@/components/app/session";
import { taka } from "@/lib/show";
import type { MapArrow, MapBox, MoneyMap as Drawing } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Hint, Part } from "./bits";

const BOX = 184, GAP = 148, ROW = 84, SPACE = 18, HEAD = 32;
const DRAWN_IN = 0.9; // seconds until the whole path is there

type Place = { x: number; y: number; height: number };
type Line = MapArrow & { key: string; x1: number; y1: number; x2: number; y2: number };

/** One column for each step of the trail. An account that many payments reach gets a taller box. */
function layOut({ columns, arrows }: Drawing) {
  const incoming = (column: number, row: number) => arrows.filter((arrow) => arrow.to[0] === column && arrow.to[1] === row);
  const heights = columns.map((column, c) => column.map((_, r) => Math.max(ROW, 26 * (incoming(c, r).length + 1))));
  const total = (column: number[]) => column.reduce((sum, height) => sum + height + SPACE, -SPACE);
  const tallest = Math.max(...heights.map(total));
  const places: Place[][] = heights.map((column, c) => {
    let y = HEAD + (tallest - total(column)) / 2;
    return column.map((height) => {
      const place = { x: c * (BOX + GAP) + 2, y, height };
      y += height + SPACE;
      return place;
    });
  });
  const seen = new Map<string, number>();
  const lines: Line[] = arrows.map((arrow) => {
    const from = places[arrow.from[0]][arrow.from[1]];
    const to = places[arrow.to[0]][arrow.to[1]];
    const same = incoming(...arrow.to).sort((a, b) => places[a.from[0]][a.from[1]].y - places[b.from[0]][b.from[1]].y);
    const name = `${arrow.from[0]} ${arrow.text}`;
    const count = (seen.get(name) ?? 0) + 1;
    seen.set(name, count);
    return {
      ...arrow, key: `${name} ${count}`, x1: from.x + BOX, y1: from.y + from.height / 2, x2: to.x,
      y2: to.y + (to.height * (same.indexOf(arrow) + 1)) / (same.length + 1),
    };
  });
  return { places, lines, width: columns.length * (BOX + GAP) - GAP + 4, height: HEAD + tallest + 2 };
}

export function MoneyMap({ map, onPath }: { map: Drawing; onPath: boolean }) {
  const { bank } = useViewer();
  const { places, lines, width, height } = layOut(map);
  // On opening, the money runs from column to column. Later, only a new arrow draws itself, and at once.
  const [opening, setOpening] = useState(true);
  useEffect(() => {
    const timer = setTimeout(() => setOpening(false), DRAWN_IN * 1000);
    return () => clearTimeout(timer);
  }, []);
  const each = Math.min(DRAWN_IN / Math.max(map.columns.length - 1, 1), 0.4);

  return (
    <Part id="map-title" title="Money map">
      {width > 300 && <p className="-mt-1 mb-2.5 text-[0.9375rem] text-muted-foreground sm:hidden">Swipe the map sideways to follow the money.</p>}
      <Panel tabIndex={0} role="region" aria-labelledby="map-title" className="overflow-x-auto">
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true" className="block text-[15px] tabular-nums">
          {lines.map((line) => <Arrow key={line.key} line={line} delay={opening ? line.from[0] * each : 0} seconds={each} size={[width, height]} />)}
          {map.columns.map((column, c) => (
            <g key={c}>
              <text x={places[c][0].x} y={15} className="fill-muted-foreground font-medium">{map.headings[c]}</text>
              {column.map((box, r) => <Box key={`${box.bank} ${box.account} ${r}`} box={box} place={places[c][r]} />)}
            </g>
          ))}
        </svg>
      </Panel>
      <ul className="sr-only">
        {lines.map((line) => <li key={line.key}>{taka(line.amount)} went from {line.text}.</li>)}
        {map.columns.flat().filter((box) => box.state === "FROZEN").map((box, n) => <li key={n}>{taka(box.amount)} is frozen at {box.bank} {box.account}.</li>)}
      </ul>
      <Hint>Each box is one account. Amounts are the stolen part of each transfer.{onPath && ` You see only transfers that touch ${bank}.`}</Hint>
    </Part>
  );
}

function Arrow({ line, delay, seconds, size }: { line: Line; delay: number; seconds: number; size: [number, number] }) {
  const mask = useId();
  const still = useReducedMotion();
  const { x1, y1, x2, y2, cash } = line;
  const path = `M${x1} ${y1}C${x1 + 30} ${y1} ${x1 + 18} ${y2} ${x1 + 48} ${y2}H${x2 - 8}`;
  const draw = {
    initial: still ? false : { pathLength: 0 }, animate: { pathLength: 1 },
    transition: { delay, duration: seconds, ease: "easeInOut" },
  } as const;
  const middle = (x1 + 48 + x2 - 8) / 2;
  return (
    <g>
      {cash ? ( // the line is dashed, so a growing mask uncovers it
        <>
          <mask id={mask} maskUnits="userSpaceOnUse" x={0} y={0} width={size[0]} height={size[1]}>
            <motion.path d={path} fill="none" stroke="#fff" strokeWidth={6} {...draw} />
          </mask>
          <path d={path} mask={`url(#${mask})`} className="fill-none stroke-risk stroke-2" strokeDasharray="6 4" />
        </>
      ) : <motion.path d={path} className="fill-none stroke-primary stroke-2" {...draw} />}
      <motion.path d={`M${x2 - 1} ${y2}l-10 -5v10z`} className={cash ? "fill-risk" : "fill-primary"}
        initial={still ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: delay + seconds * 0.85, duration: 0.12 }} />
      <text x={middle} y={y2 - 7} textAnchor="middle" className="fill-foreground font-semibold">{taka(line.amount)}</text>
      {line.payments > 1 && <text x={middle} y={y2 + 16} textAnchor="middle" className="fill-muted-foreground text-[13px]">{line.payments} payments</text>}
    </g>
  );
}

function Box({ box, place }: { box: MapBox; place: Place }) {
  const { x, y, height } = place;
  const top = y + (height - ROW) / 2;
  const cash = box.state === "CASH";
  const frozen = box.state === "FROZEN";
  const words = {
    CASH: `Gone: ${taka(box.amount)}`, AGAIN: `See also step ${box.again}`, FROZEN: `Frozen: ${taka(box.amount)}`,
    SENT: `Sent ${taka(box.amount)}`, PASSED_ON: "Passed on", NOT_FROZEN: "Not frozen",
  }[box.state];
  return (
    <g>
      <rect x={x} y={y} width={BOX} height={height} rx={10} strokeDasharray={cash ? "6 4" : undefined}
        className={cn("transition-colors duration-300", cash ? "fill-risk-soft stroke-risk" : frozen ? "fill-frozen-soft stroke-frozen stroke-2" : "fill-card stroke-input")} />
      <text x={x + 13} y={top + 25} className="fill-foreground text-[17px] font-semibold">{cash ? "Cash" : box.bank ?? "Bank not known"}</text>
      <text x={x + 13} y={top + 45} className="fill-muted-foreground">{cash ? "Withdrawn" : box.account ?? "Account not known"}</text>
      {frozen && <rect x={x + 7} y={top + 52} width={BOX - 14} height={25} rx={6} className="fill-frozen" />}
      <text x={x + 13} y={top + 69} className={cn("font-medium", cash ? "fill-risk" : frozen ? "fill-white" : box.state === "NOT_FROZEN" ? "fill-unsure" : "fill-foreground")}>{words}</text>
    </g>
  );
}
