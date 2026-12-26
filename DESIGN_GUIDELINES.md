# Design Guidelines for GovMatch

## Candidate search and notice board

Start with a short audit of the actual task, its source data and the narrowest screen. The overview prioritizes a post search, open applications and a short list of public notices. Publication dates are often missing, so show application availability and the actual deadline when known. Keep advanced filters expanded when applied or invalid. Use native links for navigation, a GET form for searches and a keyboard-scrollable region for wide vacancy tables.

Keep the Django template and CSS workflow. Reuse the palette and control radii in `static/style.css`, the notice patterns in `static/recruitment.css` and the shared field and vacancy templates. Preserve the skip link, focus rings and current navigation state. Verify guest and candidate paths, long titles, unknown dates, no results, reset, keyboard focus and reduced motion. Check at 320, 375, 768, 1024 and 1280 CSS pixels. A wide data table may scroll within its region. The whole page must fit.

### Design references

- Use [Unslop](https://github.com/heydamir/unslop) for the initial and final review. Compare [Hallmark](https://www.usehallmark.com/) themes against the task. Wayfind's schedule hierarchy suits the notice board. Retain GovMatch's readable system type and existing blue and slate palette.
- Consult [Astryx](https://astryx.atmeta.com/docs/getting-started) for component states and token conventions. Its React and StyleX toolchain is outside this project's runtime.
- Check [21st.dev search components](https://21st.dev/%40cnippet-dev/components/v-group-18) before building controls. Adapt the interaction to Django's validated fields. No external component code or account connection is required here.
- Use [Hairline](https://hairline.lucasmarkes.com/) when an illustration teaches something. Search and results rely on text and a static SVG brand mark. Avoid pointer-only information.

These references are optional design tools. No frontend package install is needed to run GovMatch.

## Core Philosophy
GovMatch is a functional, focused utility for Indian government job aspirants. The visual design must feel **clean, practical, professional, and human-designed**. Usability, readability, hierarchy, accessibility, and reliability always take precedence over visual decoration.

---

## Important Design Restrictions

- **No AI-generated aesthetic:** Avoid generic "AI startup / SaaS landing page" aesthetics, abstract geometric blobs, glowing borders, and futuristic visual gimmicks.
- **No excessive effects:** Avoid gradients, glassmorphism, neumorphism, floating cards with heavy elevation shadows, neon accents, or gradient text.
- **No card-everywhere syndrome:** Do NOT make every section or list item look like a card. Use clean structured tables, subtle dividing borders, clear tabular layout, and intentional whitespace instead.
- **No decorative clutter:** Do not add illustrations, 3D elements, or icons simply to fill space. Use icons sparingly and only where they convey clear functional status.
- **Typography:** Avoid oversized hero headings. Use clean, human, legible system/sans-serif typography with strong hierarchical weights (regular, medium, semibold) and proper line heights.
- **Controls & Buttons:** Do not make buttons pill-shaped. Use standard, purposeful button shapes with subtle radii (4px to 6px) and clear state transitions (default, hover, active, focus-visible).
- **Whitespace:** Use spacing intentionally. Avoid excessive whitespace that makes interfaces feel barren or forces unnecessary scrolling.

---

## Desired Design Approach

- **Color Palette:** Restrained, institutional, and functional:
  - Base Surface: Neutral off-white (`#f8fafc`) and crisp white (`#ffffff`).
  - Text & Accents: Deep slate (`#0f172a` primary, `#334155` secondary, `#64748b` muted).
  - Borders & Dividers: Neutral borders (`#e2e8f0` and `#cbd5e1`).
  - Verdict State Colors:
    - **Eligible:** Forest Green (`#15803d` text, `#dcfce7` background, `#86efac` border).
    - **Check / Ambiguous:** Amber/Gold (`#b45309` text, `#fef3c7` background, `#fde68a` border).
    - **Not Eligible:** Subdued Crimson (`#b91c1c` text, `#fee2e2` background, `#fca5a5` border).
- **Layout & Structure:**
  - Clear, accessible navigation bar with active state indicator.
  - Functional toolbars with real search, organisation filtering (SSC, RRB, IBPS, TNPSC, UPSC), verdict filtering, and status filtering.
  - Data-dense, well-padded tables with clear headers and inline status changers.
  - Expandable detail rows displaying exact reasons and verbatim quoted clauses from official notifications.
  - Accessible, structured forms with logical groupings, clear field labels, and explanatory helper text.
- **Rule of Thumb:**
  When choosing between a visually impressive design and a simple, functional design, always choose the simple, functional option.
