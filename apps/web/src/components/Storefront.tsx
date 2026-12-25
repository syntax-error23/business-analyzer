"use client";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";
import { motion, useSpring, useReducedMotion, useTransform } from "motion/react";

export function Storefront() {
  const { resolvedTheme } = useTheme();
  // Leave the initial light state to CSS until the browser theme is available.
  const [evening, setEvening] = useState<boolean>();
  useEffect(() => setEvening(resolvedTheme === "dark"), [resolvedTheme]);
  const reduced = useReducedMotion();
  const x = useSpring(0, { stiffness: 95, damping: 19 });
  const y = useSpring(0, { stiffness: 95, damping: 19 });
  const near = useTransform(x, (n) => -n * 0.45);
  const drift = useTransform(x, (n) => n * 1.7);
  const ink = "var(--scene-ink)",
    cream = "var(--scene-cream)",
    leaf = "var(--scene-leaf)",
    green = "var(--scene-green)",
    sun = "#f6c476",
    wood = "#c17a48";
  return (
    <button
      type="button"
      className="scene"
      aria-label="Café evening lights"
      aria-pressed={evening}
      title={evening ? "Return to morning" : "Turn on the café lights"}
      onClick={() => setEvening((v) => !v)}
      onPointerMove={(e) => {
        if (reduced || e.pointerType === "touch") return;
        const rect = e.currentTarget.getBoundingClientRect();
        x.set(((e.clientX - rect.left) / rect.width - 0.5) * 21);
        y.set(((e.clientY - rect.top) / rect.height - 0.5) * 11);
      }}
      onPointerLeave={() => {
        x.set(0);
        y.set(0);
      }}
    >
      <svg
        className="storefront"
        viewBox="0 -18 523 261"
        fill="none"
        stroke={ink}
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.55"
        aria-hidden="true"
      >
        <defs>
          <g id="sprig">
            <path d="M0 1Q-3-30 6-53M0-4l-14-27m14 22 16-28" />
            <path
              fill={green}
              d="M3-36Q-9-60 8-65Q18-55 3-36M-5-14Q-28-15-21-40Q-7-37-5-14M4-18Q3-40 22-42Q23-22 4-18"
            />
            <path stroke="#cddcb7" strokeWidth=".9" d="M4-38 7-56m-14 39-10-16M6-20l11-16" />
          </g>
          <g id="plant">
            <use href="#sprig" transform="rotate(-23) scale(.71)" />
            <use href="#sprig" transform="rotate(23) scale(.76)" />
            <use href="#sprig" />
            <path fill={wood} d="M-16-4h32L11 23h-22Z" />
            <path fill="#efb27a" d="M-18-6h36v6h-36Z" />
            <path d="m-10 4 2 14m3-14 1 14" strokeWidth="1" />
          </g>
          <g id="chair">
            <path d="M3 48 25 4Q29-3 32 3L16 48M32 48 7 27" strokeWidth="2.3" />
            <path fill={wood} d="M3 25h22v4H3zM22 6h10l-3 9H18Z" />
          </g>
          <g id="branch">
            <path d="M0 0q34-6 56-45M12-4l20-26M38-23l21-4" strokeWidth="2" />
            {Array.from({ length: 5 }, (_, i) => (
              <g key={i} transform={`translate(${i * 9 + 8} ${-i * i * 1.5 - 3}) rotate(${-i * 7})`}>
                <path fill={i % 2 ? leaf : green} d="M0 0Q-13-6-7-19Q5-14 0 0M3 0Q19-11 23-2Q17 5 3 0" />
              </g>
            ))}
          </g>
          <pattern id="hatch" width="4" height="4" patternUnits="userSpaceOnUse">
            <path d="M0 4 4 0" strokeWidth=".7" />
          </pattern>
          <linearGradient id="sunrise" x2="0" y2="1">
            <stop stopColor="#f7ae50" />
            <stop offset="1" stopColor="#ffdc8c" />
          </linearGradient>
          <linearGradient id="dusk" x2="0" y2="1">
            <stop stopColor="var(--scene-sky)" />
            <stop offset=".58" stopColor="var(--scene-dusk)" />
            <stop offset="1" stopColor="var(--scene-horizon)" />
          </linearGradient>
          <radialGradient id="halo">
            <stop stopColor="#ffe097" />
            <stop offset="1" stopColor="#ffd36a" stopOpacity="0" />
          </radialGradient>
        </defs>
        <g className="twilight" stroke="none">
          <path fill="url(#dusk)" d="M19 211C6 112 76 78 143 62C221 44 237-23 349-9Q510 11 511 207Z" />
          <path fill="#fff4ba" d="M151 91a27 27 0 1 0 28 34q-34 4-28-34" />
          {[
            [223, 38],
            [264, 10],
            [344, 8],
            [378, 30],
            [457, 81],
            [194, 65],
            [119, 97],
            [471, 112],
          ].map(([cx, cy]) => (
            <path
              key={cx}
              fill="#fff6cb"
              d="M-4 0Q0 0 0-6Q0 0 4 0Q0 0 0 6Q0 0-4 0"
              transform={`translate(${cx} ${cy})`}
            />
          ))}
        </g>
        <motion.g style={{ x: drift, y }}>
          <g className="sunlight">
            <circle r="62" cx="137" cy="105" fill="url(#sunrise)" stroke="none" />
            {Array.from({ length: 11 }, (_, i) => (
              <path
                key={i}
                d="M137 34v-9"
                stroke="#efa143"
                transform={`rotate(${i * 14 - 76} 137 105)`}
              />
            ))}
          </g>
          <path
            className="clouds"
            stroke="#90a691"
            fill={cream}
            strokeWidth="1.25"
            d="M24 103h79q-4-10-16-8c-5-22-33-22-39-4q-13-3-16 7h-8m44 11h25M395 60h98q-1-8-13-7c-4-15-23-17-30-5q-12-4-18 7h-8m20 11h27"
          />
          <path
            className="birds"
            d="M56 48q7 0 10 6 3-7 10-8m8-11q5-1 8 4 3-6 8-6m-9 31q4-1 8 3 1-5 7-6"
          />
        </motion.g>
        <motion.g style={{ x }} stroke="none">
          <path fill="var(--scene-ridge)" d="M12 212q9-79 73-79t146-32q97-40 160 6t108 98Z" />
          <path
            fill="var(--scene-hill)"
            d="M19 212q44-52 98-52t96-20q70-49 132-24t74 18q26-27 60 12t31 51v22H17Z"
          />
        </motion.g>
        <ellipse cx="267" cy="219" rx="227" ry="7" fill="var(--scene-ground)" stroke="none" />
        <path d="M22 219h467M93 227h93m-124-3h17m211 5h97m18-3h31M178 214h179" />
        <g className="tree">
          <path d="m380 219 14-142 14 2-13 140Z" fill="#bb885c" />
          <path d="m395 152-24-37m24 24 38-49m-35 72 31-28" strokeWidth="4" />
          <path
            fill={leaf}
            d="M390 121q-16 13-30-1c-20 3-31-16-23-32-12-18 4-35 20-33q-1-22 22-23c10-22 40-14 45 2 22-4 41 16 35 35 23 19 11 37-2 41-3 23-33 26-45 14q-9 10-22-3Z"
          />
          <path d="M394 167q12-41 8-111m0 59 28-37m-30 15-21-33m24 14 9-24m-15 79-22-26m43-10 21-3" />
          {Array.from({ length: 42 }, (_, i) => (
            <path
              key={i}
              strokeWidth="1.1"
              d={`M${404 + Math.sin(i * 33) * (53 - (i % 4) * 6)} ${77 + Math.cos(i * 33) * (47 - (i % 4) * 6)}q1 5 5 2`}
            />
          ))}
        </g>
        <path fill={cream} d="M178 58h190v157H178z" />
        <path fill="#e7d7b3" d="M178 57h190v8H178zm0 47h190v18H178z" />
        <path fill={ink} d="M188 112h104v76H188zm115 0h54v103h-54z" />
        <path className="glass" fill="#85ae9f" d="M193 118h94v63h-94zm115 0h44v67h-44z" />
        <path className="shade" fill="#527d6d" stroke="none" d="M194 119h91l-91 54zm115 0h42l-42 39z" />
        <path
          d="m246 155 17-18m-12 20 16-17m57 24 16-16m-12 19 8-8"
          stroke="#f5ecd0"
          strokeWidth="1.2"
        />
        <path fill={sun} d="M219 119v16q-8 0-10 10h20q-2-10-10-10m42-16v16q-8 0-10 10h20q-2-10-10-10" />
        <g className="lamp" stroke="none" fill="url(#halo)">
          <circle cx="219" cy="146" r="26" />
          <circle cx="261" cy="146" r="26" />
        </g>
        <path d="M239 118v64m-45-21h92" strokeWidth="3" />
        <g fill={cream}>
          <path d="M202 170h15v8h-15zM219 170h15v8h-15zM249 166h21v12h-21z" />
          <circle cx="259" cy="171" r="3" />
          <path d="M314 166v10" stroke={cream} strokeWidth="3" />
        </g>
        <path fill={wood} d="M310 192h40v16h-40zM181 184h116v6H181z" />
        <path fill="url(#hatch)" d="M185 191h107v5H185z" />
        <path d="M175 44h197v15H175z" fill={green} />
        <rect x="205" y="23" width="136" height="42" rx="4" fill={cream} strokeWidth="2" />
        <rect x="209" y="27" width="128" height="34" rx="2" strokeWidth="1" />
        <text
          x="273"
          y="52"
          textAnchor="middle"
          fontFamily="Georgia,serif"
          fontSize="23"
          letterSpacing="5"
          fontWeight="bold"
          stroke="none"
          fill={ink}
        >
          CAFÉ
        </text>
        {Array.from({ length: 13 }, (_, i) => (
          <path
            key={i}
            fill={i % 2 ? cream : green}
            d={`M${183 + i * 15} 67h15L${173 + (i + 1) * 17} 103v4a8.5 8.5 0 0 1-17 0v-4Z`}
            transform="translate(-8 0)"
          />
        ))}
        <path d="M165 103h221M175 67h195" />
        <path d="M296 216h69v4h-69z" fill={cream} />
        <motion.g style={{ x: near }}>
          <use href="#plant" transform="translate(177 196) scale(.99)" />
          <use href="#plant" transform="translate(374 196) scale(.97)" />
          <use href="#plant" transform="translate(410 202) scale(.7)" />
        </motion.g>
        <path fill={wood} d="m253 216 11-56h29l9 56h-6l-7-37-6 37Z" />
        <path fill={cream} d="m251 217 9-58h33l-9 58h-5v-5h-22l-1 5z" />
        <path fill={green} d="m258 206 6-42h24l-7 42Z" />
        <path
          stroke={cream}
          d="m266 194 11 0m-12 4h9m-7-19h11q0 11-7 9-5 0-4-9m11 1q7 0-1 5m-6-9 1-4m3 4 1-4"
        />
        <use href="#chair" transform="translate(71 169) scale(-1 1) translate(-28 0)" />
        <use href="#chair" transform="translate(118 169)" />
        <path d="M105 180v37m-14 0h28" strokeWidth="3" />
        <path fill={wood} d="M77 176h57v5H77z" />
        <path d="M90 166h13q0 9-6 9t-7-9m13 1q8 0 0 5" fill={cream} />
        <path className="steam" d="M94 162q-3-3 0-6t0-5m5 11q-3-2 0-6" />
        <use href="#plant" transform="translate(119 169) scale(.29)" />
        <use href="#plant" transform="translate(42 206) scale(.54)" />
        <g className="leaves">
          <use href="#branch" transform="translate(431 217) rotate(-24) scale(1.25)" />
          <use href="#branch" transform="translate(443 218) rotate(-69) scale(.97)" />
          <use href="#branch" transform="translate(433 220) rotate(12) scale(.8)" />
        </g>
      </svg>
    </button>
  );
}
