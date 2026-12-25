# EcoPulse - Engineering & Project Rules

1. **No Em Dashes:** Use ASCII hyphens (`-`), colons, commas, or parentheses in all docs, code comments, UI copy, report, and slides.
2. **No Inline CSS Styles:** Use dedicated CSS stylesheets, semantic class names, and `:root` custom properties (`frontend/src/styles/tokens.css`, `frontend/src/styles/app.css`). Never scatter `style={{ ... }}` in React components (except dynamic library props like Leaflet polygon `pathOptions`).
3. **Offline-Safe Demo:** All API responses must work from cached `data/` files even if external internet fails during the viva. External refreshes (`Open-Meteo` / `Overpass`) fail gracefully with cached fallback and a clear status indicator (`live` vs `cached`).
4. **Scientific Transparency:** Explicitly label real inputs (`OSM` morphology, `Open-Meteo` weather/elevation) vs. physics-calibrated micro-grid temperature targets in UI, API metadata, report, and PPT. Never fabricate real-world station accuracy claims.
5. **Typed Contracts:** Use `Pydantic v2` models on every FastAPI request/response and matching TypeScript interfaces in `frontend/src/types.ts`.
6. **Clean Code Organization:** Keep temp/report/PPT builder scripts in scratch outside the workspace repo so `EcoPulse/` stays clean. Store final `.docx` and `.pptx` under `deliverables/`.
7. **Verification Before Completion:** Run backend `pytest`, confirm `vite build` passes with zero TypeScript errors, visually inspect the running app in a real browser, and inspect generated `.docx`/`.pptx` outputs before claiming completion.
